#!/usr/bin/env python3
"""Create (or update) a ReadnWin user from the command line.

Portable replacement for the old script that hard-coded another machine's path.

Usage:
    python create_user.py --email admin@example.com --password 'Str0ng!Pass' \
        --username admin --role super_admin

Run `python scripts/seed_permissions.py` first so the role hierarchy exists.
"""
import argparse
import os
import sys

# Make the backend package importable regardless of the caller's cwd.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.database import SessionLocal
from core.security import get_password_hash
from models.role import Role
from models.user import User


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create or update a ReadnWin user")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--username", default=None)
    parser.add_argument("--role", default="user", help="Role name, e.g. user/admin/super_admin")
    parser.add_argument("--first-name", default=None)
    parser.add_argument("--last-name", default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    username = args.username or args.email.split("@")[0]
    db = SessionLocal()
    try:
        role = db.query(Role).filter(Role.name == args.role).first()
        if not role:
            print(f"❌ Role '{args.role}' does not exist. Run scripts/seed_permissions.py first.")
            return 1

        user = db.query(User).filter(User.email == args.email).first()
        if user:
            user.password_hash = get_password_hash(args.password)
            user.username = username
            user.role_id = role.id
            user.is_active = True
            user.is_email_verified = True
            action = "updated"
        else:
            user = User(
                email=args.email,
                username=username,
                password_hash=get_password_hash(args.password),
                first_name=args.first_name,
                last_name=args.last_name,
                role_id=role.id,
                is_active=True,
                is_email_verified=True,
            )
            db.add(user)
            action = "created"

        db.commit()
        db.refresh(user)
        print(f"✅ User {action}: id={user.id} email={user.email} role={role.name}")
        return 0
    except Exception as exc:  # pragma: no cover - CLI feedback
        db.rollback()
        print(f"❌ Error: {exc}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
