"""Manual Azure invitation check.

This script does not send email unless both --send and EMAIL_SMOKE_TO are set.
Do not point it at the live academic database unless you intend to create one pending teacher.
"""
from __future__ import annotations

import argparse
import os
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare or send one invitation email")
    parser.add_argument("--send", action="store_true", help="Actually create a pending teacher and send email")
    parser.add_argument("--name", default="Invitation Test")
    args = parser.parse_args()
    recipient = os.environ.get("EMAIL_SMOKE_TO", "").strip()
    if not args.send:
        print("No email was sent.")
        print("To send one message yourself, set EMAIL_SMOKE_TO and rerun with --send.")
        print("Confirm FRONTEND_BASE_URL is a link that recipient can open, then restart the API first.")
        return
    if not recipient or "@" not in recipient:
        print("Set EMAIL_SMOKE_TO to the inbox that should receive the invitation.", file=sys.stderr)
        raise SystemExit(2)
    from app.db.session import SessionLocal
    from app.models.entities import User
    from app.services.account_tokens import issue_token
    from app.services.email_outbox import queue_account_email
    from app.core.security import hash_password, new_token
    from app.models.enums import UserRole

    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == recipient.lower()).one_or_none()
        if existing is not None:
            print("That email already has an account. No message was sent.")
            return
        user = User(
            full_name=args.name,
            email=recipient.lower(),
            password_hash=hash_password(new_token(24)),
            role=UserRole.TEACHER.value,
            is_active=False,
            must_change_password=True,
        )
        db.add(user)
        db.flush()
        raw = issue_token(db, user, "ACTIVATE", hours=72)
        db.commit()
        info = queue_account_email(db, user, "ACTIVATE", raw, None)
        print(f"status={info['email']['status']}")
        print(info["delivery"])
        print("The activation token was not printed.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
