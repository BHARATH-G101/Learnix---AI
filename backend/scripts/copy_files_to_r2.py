"""Copy the files already on this computer (uploads, datasets, trained models) into Cloudflare R2.

Run once after you add the R2 settings, from the backend folder:

    .\\.venv\\Scripts\\python.exe scripts\\copy_files_to_r2.py

It reads R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and R2_BUCKET from .env (or the environment),
uploads every file under backend/data/uploads, datasets and models with the same name the database uses
(e.g. "uploads/ab12.pdf"), and skips files that are already in the bucket. Local files are not deleted.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.paths import DATA_SUBDIRS  # noqa: E402
from app.core.storage import get_storage  # noqa: E402


def main() -> int:
    s = get_settings()
    if not s.r2_configured:
        print("R2 is not configured. Set R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and R2_BUCKET in .env first.")
        return 1
    st = get_storage()
    print(f"Copying files from {s.data_dir} to {st.description}")
    copied = skipped = failed = 0
    for sub in DATA_SUBDIRS:
        folder = s.data_dir / sub
        if not folder.exists():
            continue
        for f in sorted(p for p in folder.rglob("*") if p.is_file() and p.name != ".gitkeep"):
            key = f.relative_to(s.data_dir).as_posix()
            try:
                if st.exists(key):
                    skipped += 1
                    continue
                st.put(key, f.read_bytes())
                copied += 1
                print(f"  uploaded {key} ({f.stat().st_size:,} bytes)")
            except Exception as exc:
                failed += 1
                print(f"  FAILED   {key}: {exc}")
    print(f"Done: {copied} uploaded, {skipped} already in R2, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
