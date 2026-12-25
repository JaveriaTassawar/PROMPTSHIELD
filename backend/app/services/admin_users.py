"""Account management for admins, and the audit trail that goes with it.

FOUR RULES:

1. THE CHANGE AND ITS AUDIT ROW ARE ONE TRANSACTION.

   Nothing here commits; the caller does, once. An action that is not
   recorded does not happen.

2. THE LAST ACTIVE ADMIN CANNOT BE REMOVED, EVEN BY TWO REQUESTS AT ONCE.

   Counting admins and then updating leaves a gap: two admins demoting
   each other at the same moment would both count two, and both succeed.
   So the count is part of the UPDATE's own WHERE clause. SQLite runs
   writes one at a time, which makes that atomic; PostgreSQL does not, so
   the admin rows are locked first (SQLite ignores FOR UPDATE).

3. ADMINS CANNOT ACT ON THEIR OWN ACCOUNT.

   It is the easiest way to lock yourself out by mistake, and it stops a
   stolen admin session from being turned into a new password.

4. LOSING ACCESS ENDS EVERY SESSION.

   Deactivation and a completed reset replace the user's session stamp, so
   tokens issued earlier stop working and stay dead after reactivation.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session, aliased

from app.core.security import hash_password
from app.models import audit_log as audit
from app.models.audit_log import AuditLog
from app.models.password_reset import PasswordResetToken
from app.models.user import User, new_session_stamp

RESET_LINK_MINUTES = 30

# Recorded as the actor when a command is run on the server.
SERVER_ACTOR = "server command"


class ActionRefused(RuntimeError):
    """The account's current state does not allow this. A 409."""


LAST_ADMIN_DETAIL = "This is the last active admin account. Make someone else an admin first."
OWN_ACCOUNT_DETAIL = "You can't do this to your own account. Ask another admin."
INACTIVE_RESET_DETAIL = "Reactivate this account before resetting its password."


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def record(
    db: Session, actor: User | None, action: str, target: User, detail: str | None = None
) -> None:
    db.add(
        AuditLog(
            actor_id=actor.user_id if actor else None,
            actor_email=actor.email if actor else SERVER_ACTOR,
            action=action,
            target_id=target.user_id,
            target_email=target.email,
            detail=detail,
        )
    )


def search_condition(term: str):
    """Match a name or email. `%` and `_` are escaped, so they are searched
    for literally rather than matching everything."""
    pattern = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return or_(
        User.user_name.ilike(pattern, escape="\\"),
        User.email.ilike(pattern, escape="\\"),
    )


def _is_active_admin(user: User) -> bool:
    return user.role == "admin" and user.is_active


def active_admin_count(db: Session) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == "admin", User.is_active.is_(True))
        )
        or 0
    )


def _refuse_own_account(db: Session, actor: User, target: User) -> None:
    if actor.user_id != target.user_id:
        return
    if active_admin_count(db) <= 1:
        raise ActionRefused(LAST_ADMIN_DETAIL)
    raise ActionRefused(OWN_ACCOUNT_DETAIL)


def _remove_admin_power(db: Session, user: User, **values) -> None:
    """Apply `values` to an active admin who is about to stop being one,
    refusing if nobody else would be left. See rule 2."""
    db.execute(
        select(User.user_id)
        .where(User.role == "admin", User.is_active.is_(True))
        .order_by(User.user_id)
        .with_for_update()
    ).all()

    other = aliased(User)
    others = (
        select(func.count())
        .select_from(other)
        .where(
            other.role == "admin",
            other.is_active.is_(True),
            other.user_id != user.user_id,
        )
        .scalar_subquery()
    )
    result = db.execute(
        update(User)
        .where(User.user_id == user.user_id, others > 0)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise ActionRefused(LAST_ADMIN_DETAIL)
    db.refresh(user)


def change_role(db: Session, actor: User, target: User, role: str) -> None:
    if target.role == role:
        return
    _refuse_own_account(db, actor, target)

    before = target.role
    if _is_active_admin(target):
        _remove_admin_power(db, target, role=role)
    else:
        target.role = role
    record(db, actor, audit.ROLE_CHANGED, target, f"{before} to {role}")


def set_active(db: Session, actor: User, target: User, is_active: bool) -> None:
    if target.is_active == is_active:
        return
    _refuse_own_account(db, actor, target)

    if is_active:
        target.is_active = True
        record(db, actor, audit.ACCOUNT_REACTIVATED, target)
        return

    values = {"is_active": False, "session_stamp": new_session_stamp()}
    if _is_active_admin(target):
        _remove_admin_power(db, target, **values)
    else:
        for name, value in values.items():
            setattr(target, name, value)
    # An unused reset link must not outlive the account's access.
    _drop_reset_links(db, target)
    record(db, actor, audit.ACCOUNT_DEACTIVATED, target)


def delete_user(db: Session, actor: User, target: User) -> None:
    """Delete the account and its personal records.

    What happens to related data is set by the models: simulation sessions,
    learning progress, logged-out tokens and reset links go with the
    account; prompts and their analyses stay, no longer linked to anyone,
    so system-wide statistics keep their totals.
    """
    _refuse_own_account(db, actor, target)

    if _is_active_admin(target):
        # Takes the same guarded path, in the same transaction.
        _remove_admin_power(db, target, is_active=False)
    record(db, actor, audit.ACCOUNT_DELETED, target, f"role was {target.role}")
    db.delete(target)


# --- password reset --------------------------------------------------------


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _drop_reset_links(db: Session, user: User) -> None:
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.user_id))


def issue_reset(db: Session, actor: User, target: User) -> tuple[str, datetime]:
    """Create a one-time token. Returned once, never stored, never logged.

    The current password keeps working until the link is used, so issuing
    one by mistake locks nobody out.
    """
    _refuse_own_account(db, actor, target)
    if not target.is_active:
        raise ActionRefused(INACTIVE_RESET_DETAIL)

    _drop_reset_links(db, target)  # a new link replaces the old one
    token = secrets.token_urlsafe(32)
    expires_at = _utcnow() + timedelta(minutes=RESET_LINK_MINUTES)
    db.add(
        PasswordResetToken(
            token_hash=_hash_token(token), user_id=target.user_id, expires_at=expires_at
        )
    )
    record(db, actor, audit.RESET_ISSUED, target, f"link valid for {RESET_LINK_MINUTES} minutes")
    return token, expires_at


def set_password(user: User, password: str) -> None:
    """Store a new password and end every existing session."""
    user.password_hash = hash_password(password)
    user.session_stamp = new_session_stamp()


def complete_reset(db: Session, token: str, password: str) -> bool:
    """Set the password if the token is good. False otherwise, without
    saying why: used, expired and invented look the same from outside."""
    token_hash = _hash_token(token)
    row = db.get(PasswordResetToken, token_hash)
    if row is None or row.expires_at <= _utcnow():
        return False
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        return False

    # Deleting the row is what claims the link. If two requests arrive
    # together, only one of them deletes it.
    claimed = db.execute(
        delete(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        db.rollback()
        return False

    set_password(user, password)
    record(db, user, audit.RESET_COMPLETED, user)
    return True
