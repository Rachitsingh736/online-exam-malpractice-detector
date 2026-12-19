"""Create the first administrator. Does not replace an existing one.

Run from the backend directory:

    python -m app.scripts.bootstrap_admin

In a terminal, the command asks for the name, email, and password.
Password entry is hidden. A non-interactive run can supply
ADMIN_NAME, ADMIN_EMAIL, and ADMIN_PASSWORD instead.
"""
from __future__ import annotations

import getpass
import os
import sys

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.entities import User
from app.models.enums import UserRole
from app.services.account_tokens import password_is_strong
from app.services.audit import record_audit


def _interactive() -> tuple[str, str, str]:
    if not sys.stdin.isatty():
        print("Run python -m app.scripts.bootstrap_admin in a terminal. It will ask for the administrator details.", file=sys.stderr)
        raise SystemExit(2)
    name = input("Administrator full name: ").strip()
    email = input("Administrator email: ").strip().lower()
    password = getpass.getpass("New password: ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        print("The passwords do not match.", file=sys.stderr)
        raise SystemExit(2)
    return name, email, password


def _from_environment() -> tuple[str, str, str] | None:
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    name = os.environ.get("ADMIN_NAME", "").strip()
    password = os.environ.get("ADMIN_PASSWORD", "")
    if not email and not name and not password:
        return None
    confirm = os.environ.get("ADMIN_PASSWORD_CONFIRM", "")
    if confirm and confirm != password:
        print("The passwords do not match.", file=sys.stderr)
        raise SystemExit(2)
    return name, email, password


def main() -> None:
    provided = _from_environment()
    name, email, password = provided if provided is not None else _interactive()
    if not name or "@" not in email or not password_is_strong(password):
        print("Enter a name, an email address, and a password of 8 or more characters with a letter and a number.", file=sys.stderr)
        raise SystemExit(2)
    db = SessionLocal()
    try:
        if db.query(User).filter(User.role == UserRole.ADMIN.value).first() is not None:
            print("An administrator already exists. No password was changed and no second administrator was created.")
            return
        admin = User(
            full_name=name,
            email=email,
            password_hash=hash_password(password),
            role=UserRole.ADMIN.value,
            is_active=True,
            must_change_password=False,
        )
        db.add(admin)
        db.flush()
        record_audit(db, admin.id, "admin_bootstrapped", "user", admin.id, "Initial administrator created")
        db.commit()
        print(f"Created administrator {email}. Password was not printed back.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
