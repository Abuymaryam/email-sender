"""Command line helpers.

  python -m app.cli create-admin --email you@example.com      (prompts for the password)
  python -m app.cli reset-password --email you@example.com
  python -m app.cli rotate-keys                               (re-encrypt SMTP passwords with the primary key)
  python -m app.cli generate-keys                             (print a new SECRET_KEY and ENCRYPTION_KEY)
"""
from __future__ import annotations

import argparse
import getpass
import secrets
import sys

from cryptography.fernet import Fernet


def _password(prompt: str = "Password: ") -> str:
    pw = getpass.getpass(prompt)
    if len(pw) < 10:
        sys.exit("Password must be at least 10 characters.")
    if getpass.getpass("Repeat password: ") != pw:
        sys.exit("Passwords do not match.")
    return pw


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("create-admin", "reset-password"):
        p = sub.add_parser(name)
        p.add_argument("--email", required=True)
    sub.add_parser("rotate-keys")
    sub.add_parser("generate-keys")
    args = parser.parse_args()

    if args.cmd == "generate-keys":
        print(f"SECRET_KEY={secrets.token_urlsafe(48)}")
        print(f"ENCRYPTION_KEY={Fernet.generate_key().decode()}")
        return

    from sqlalchemy import select

    from app.core.crypto import rotate_secret
    from app.core.db import session_scope
    from app.core.security import hash_password
    from app.models import SenderAccount, User

    with session_scope() as db:
        if args.cmd == "create-admin":
            email = args.email.strip().lower()
            if db.scalar(select(User).where(User.email == email)):
                sys.exit("A user with this email already exists. Use reset-password.")
            db.add(User(email=email, password_hash=hash_password(_password()), role="admin"))
            print(f"Created administrator {email}")
        elif args.cmd == "reset-password":
            user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
            if not user:
                sys.exit("No such user.")
            user.password_hash = hash_password(_password("New password: "))
            print("Password updated.")
        elif args.cmd == "rotate-keys":
            n = 0
            for acct in db.scalars(select(SenderAccount)).unique():
                acct.password_encrypted = rotate_secret(acct.password_encrypted)
                n += 1
            print(f"Re-encrypted {n} account credential(s) with the primary key.")


if __name__ == "__main__":
    main()
