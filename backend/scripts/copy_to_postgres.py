"""Copy your Learnix data from the local SQLite database into PostgreSQL (e.g. Supabase).

Copies every table (accounts, knowledge with its vectors, documents, chats, NLP history, datasets, models,
predictions, activity and audit logs, settings). The target must be empty. The local database is first brought
up to date (the same small update starting the app does); its data is not changed.

    # PowerShell, from the backend folder. Use the Supabase *Session pooler* connection string:
    $env:TARGET_DATABASE_URL = "postgresql+psycopg://postgres.abcd:PASSWORD@aws-0-region.pooler.supabase.com:5432/postgres"
    .\\.venv\\Scripts\\python.exe scripts\\copy_to_postgres.py

Options: --source path/to/learnix.db (default: backend/data/learnix.db)
Uploaded files, dataset files and trained model files stay in backend/data (copy that folder to the server
if it has a persistent disk; otherwise re-upload datasets and retrain models there).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default=str(BACKEND / "data" / "learnix.db"))
    ap.add_argument("--target", default=os.environ.get("TARGET_DATABASE_URL"), help="or set TARGET_DATABASE_URL")
    a = ap.parse_args()
    if not a.target or not a.target.startswith("postgresql"):
        print("Set TARGET_DATABASE_URL to a postgresql+psycopg://... connection string (see the top of this file).")
        return 1
    if a.target.startswith("postgresql://"):
        a.target = "postgresql+psycopg://" + a.target[len("postgresql://"):]
    src_path = Path(a.source)
    if not src_path.exists():
        print(f"SQLite database not found: {src_path}")
        return 1

    # Load the app's table definitions without connecting the app to either database.
    os.environ["DATABASE_URL"] = f"sqlite:///{src_path.as_posix()}"
    from sqlalchemy import create_engine, func, select, text

    from app.core import database
    from app.db import models  # noqa: F401  (registers tables)

    meta = database.Base.metadata
    src = create_engine(f"sqlite:///{src_path.as_posix()}", connect_args={"check_same_thread": False})
    dst = create_engine(a.target, connect_args={"prepare_threshold": None})

    # Bring the local SQLite schema up to date (as app start-up does), then create the schema on the target.
    database.engine = src
    database.init_db()
    database.engine = dst
    database.init_db()

    with dst.connect() as c:
        if c.scalar(select(func.count()).select_from(meta.tables["users"])):
            print("The target database already has accounts. Use an empty database (nothing was copied).")
            return 1

    total = 0
    with src.connect() as s, dst.begin() as d:
        for table in meta.sorted_tables:  # parents before children (foreign keys)
            rows = [dict(r._mapping) for r in s.execute(select(table))]
            if rows:
                for i in range(0, len(rows), 500):
                    d.execute(table.insert(), rows[i:i + 500])
                if "id" in table.c and table.c.id.autoincrement:
                    d.execute(text(f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                                   f"(SELECT COALESCE(MAX(id), 1) FROM {table.name}))"))
            print(f"  {table.name:<20} {len(rows):>6} rows")
            total += len(rows)
    print(f"Done: copied {total} rows into PostgreSQL. Point DATABASE_URL at it to use it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
