"""Set up admin accounts from the server.

    python -m app.seed.make_admin --create "Full Name" name@example.com
    python -m app.seed.make_admin --list
    python -m app.seed.make_admin --reset-password name@example.com
    python -m app.seed.make_admin name@example.com        (promote an existing account)

Registration deliberately refuses `admin` (Task 50), so on a fresh database
this is the only way in. It needs direct access to the server, which is the
point: the first admin is not something the API can hand out. After that,
admins can also promote people from the Admin Panel.

USE --create FOR THE TEAM. It makes a separate account that is an admin from
the start, so nobody's admin account is also the one they test prompts with.

THE PASSWORD IS TYPED AT A PROMPT, never passed as an argument, where it
would stay in the shell history. Every change here is written to the audit
log as "server command".
"""

from __future__ import annotations

import sys
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import audit_log as audit
from app.models.prompt import Prompt
from app.models.user import User, normalise_email
from app.schemas.auth import RegisterRequest
from app.services import admin_users

USAGE = """usage:
  python -m app.seed.make_admin --create "Full Name" <email>   new, separate admin account
  python -m app.seed.make_admin --list                         show every admin
  python -m app.seed.make_admin --reset-password <email>       if no other admin can help
  python -m app.seed.make_admin <email>                        promote an existing account"""


def find_user(db: Session, email: str) -> User | None:
    """Matched case-insensitively, the same way login treats email."""
    return db.scalar(select(User).where(func.lower(User.email) == normalise_email(email)))


def make_admin(db: Session, email: str) -> User | None:
    """Set the account's role to admin. Returns None if no such account."""
    user = find_user(db, email)
    if user is None:
        return None
    if user.role != "admin":
        admin_users.record(db, None, audit.ROLE_CHANGED, user, f"{user.role} to admin")
        user.role = "admin"
        db.commit()
    return user


def create_admin(db: Session, name: str, email: str, password: str) -> User:
    """Create a separate admin account.

    Raises ValueError for a bad name, email or password (the sign-up rules
    apply) or an email that already has an account.
    """
    try:
        details = RegisterRequest(name=name, email=email, password=password)
    except ValidationError as error:
        # Only the message: the full error repeats the input, password included.
        first = error.errors()[0]
        raise ValueError(f"{first['loc'][0]}: {first['msg']}") from None

    if find_user(db, details.email) is not None:
        raise ValueError(f"{details.email} already has an account")

    user = User(
        user_name=details.user_name,
        email=details.email,
        password_hash=hash_password(details.password),
        role="admin",
    )
    db.add(user)
    db.flush()  # assigns user_id for the audit row
    admin_users.record(db, None, audit.ADMIN_CREATED, user)
    db.commit()
    return user


def _ask_password() -> str:
    password = getpass("New password (at least 8 characters): ")
    if getpass("Type it again: ") != password:
        raise ValueError("the passwords don't match")
    return password


def _create(db: Session, name: str, email: str) -> int:
    user = create_admin(db, name, email, _ask_password())
    print(f"created admin account {user.email}")
    return 0


def _list(db: Session) -> int:
    admins = db.scalars(select(User).where(User.role == "admin").order_by(User.user_id)).all()
    for user in admins:
        print(f"{user.email}  {user.user_name}  {'active' if user.is_active else 'deactivated'}")
    print(f"{len(admins)} admin account(s)")
    return 0


def _reset_password(db: Session, email: str) -> int:
    user = find_user(db, email)
    if user is None:
        raise ValueError(f"no account with email {email!r}")
    password = _ask_password()
    # Same rules as sign-up.
    try:
        RegisterRequest(name=user.user_name, email=user.email, password=password)
    except ValidationError as error:
        raise ValueError(error.errors()[0]["msg"]) from None
    admin_users.set_password(user, password)
    admin_users.record(db, None, audit.RESET_COMPLETED, user)
    db.commit()
    print(f"password changed for {user.email}; existing sessions are signed out")
    return 0


def _promote(db: Session, email: str) -> int:
    user = make_admin(db, email)
    if user is None:
        raise ValueError(f"no account with email {email!r} -- use --create to make one")
    print(f"{user.email} is now an admin (takes effect on their next request)")
    if not user.is_active:
        print("note: this account is deactivated and cannot sign in until it is reactivated")
    if db.scalar(select(func.count()).select_from(Prompt).where(Prompt.user_id == user.user_id)):
        print("note: this account has been used to submit prompts -- prefer a separate one (--create)")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    match args:
        case ["--create", name, email]:
            command = lambda db: _create(db, name, email)  # noqa: E731
        case ["--list"]:
            command = _list
        case ["--reset-password", email]:
            command = lambda db: _reset_password(db, email)  # noqa: E731
        case [email] if not email.startswith("-"):
            command = lambda db: _promote(db, email)  # noqa: E731
        case _:
            print(USAGE)
            return 2

    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        return command(db)
    except ValueError as error:
        print(f"error: {error}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
