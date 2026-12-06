"""Promote an existing account to admin.

Run on the server:  python -m app.seed.make_admin someone@example.com

Registration deliberately refuses `admin` (Task 50), so without this there
is no way to reach the admin panel on a fresh database. It needs direct
database access, which is the point: granting admin is an administrative
action, not something the API offers.

The account must already exist -- register it through the app first. It is
promoted, not created, so no password ever passes through this script.
"""

from __future__ import annotations

import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import User


def make_admin(db: Session, email: str) -> User | None:
    """Set the account's role to admin. Returns None if no such account.

    Matched case-insensitively, the same way login treats email.
    """
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None:
        return None
    user.role = "admin"
    db.commit()
    return user


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python -m app.seed.make_admin <email>")
        return 2

    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        user = make_admin(db, args[0])
    finally:
        db.close()

    if user is None:
        print(f"no account with email {args[0]!r} -- register it in the app first")
        return 1
    print(f"{user.email} is now an admin (takes effect on their next request)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
