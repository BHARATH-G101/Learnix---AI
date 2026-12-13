"""Recover access: make an account an admin and set its password, straight in the database.

Use this when you can no longer sign in as an administrator. Run it from the backend folder:

    python scripts/reset_admin.py --email you@example.com

You are asked for the new password (it is not shown or saved anywhere except as a bcrypt hash).
If no account has that email, one is created. Uses the same database settings as the app (.env).
For scripted use you can pass the password in the LEARNIX_NEW_PASSWORD environment variable instead.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select  # noqa: E402

from app.core.database import SessionLocal, init_db  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.models import User  # noqa: E402
from app.schemas import check_strength  # noqa: E402
from app.services.logs import record_audit  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--email", required=True, help="sign-in email of the account to make admin")
    ap.add_argument("--name", default="Administrator", help="display name if a new account is created")
    a = ap.parse_args()

    password = os.environ.get("LEARNIX_NEW_PASSWORD")
    if not password:
        password = getpass.getpass("New password: ")
        if password != getpass.getpass("Repeat new password: "):
            print("Passwords do not match.")
            return 1
    try:
        check_strength(password)
    except ValueError as exc:
        print(f"Password rejected: {exc}")
        return 1
    if not 8 <= len(password) <= 72:
        print("Password must be 8-72 characters.")
        return 1

    init_db()
    email = a.email.strip().lower()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        created = user is None
        if created:
            user = User(email=email, full_name=a.name, hashed_password="", role="admin")
            db.add(user)
        user.hashed_password = hash_password(password)
        previous_role = None if created else user.role
        user.role = "admin"
        user.is_active = True
        user.sessions_valid_after = datetime.now(timezone.utc)  # old sessions of this account end
        db.commit()
        db.refresh(user)
        record_audit(db, "user.admin_recovery", user_id=user.id, resource="user", resource_id=user.id,
                     details={"created": created, "previous_role": previous_role, "via": "scripts/reset_admin.py"})
        print(f"{'Created' if created else 'Updated'} account #{user.id} {user.email}: role admin, active, password set.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
