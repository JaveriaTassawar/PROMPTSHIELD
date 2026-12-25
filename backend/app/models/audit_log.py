"""AuditLog model: who did what to whose account, and when.

Task 65 left role changes, deletion and password resets out of the admin
API because there was no audit trail. This is that trail.

THREE DECISIONS:

1. EMAILS ARE COPIED IN, NOT ONLY REFERENCED.

   A foreign key alone would lose the answer exactly when it matters: once
   the account is deleted there is nothing left to join to. So each row
   keeps the actor's and target's email as they were at the time.

2. THE TARGET ID IS A PLAIN INTEGER, NOT A FOREIGN KEY.

   A record of a deletion has to outlive the deleted row. The actor id is
   a foreign key, SET NULL, because an admin can be deleted too.

3. NOTHING SECRET IS EVER WRITTEN HERE.

   A password reset records that a link was issued and when it was used,
   never the link itself or a password.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

ROLE_CHANGED = "role_changed"
ACCOUNT_DEACTIVATED = "account_deactivated"
ACCOUNT_REACTIVATED = "account_reactivated"
ACCOUNT_DELETED = "account_deleted"
RESET_ISSUED = "password_reset_issued"
RESET_COMPLETED = "password_reset_completed"
ADMIN_CREATED = "admin_created"

AUDIT_ACTIONS = (
    ROLE_CHANGED,
    ACCOUNT_DEACTIVATED,
    ACCOUNT_REACTIVATED,
    ACCOUNT_DELETED,
    RESET_ISSUED,
    RESET_COMPLETED,
    ADMIN_CREATED,
)


class AuditLog(Base):
    """One sensitive action on an account."""

    __tablename__ = "audit_logs"

    audit_id: Mapped[int] = mapped_column(primary_key=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )

    # Null for a command run on the server, or once that admin is deleted.
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_email: Mapped[str] = mapped_column(String(255), nullable=False)

    action: Mapped[str] = mapped_column(String(40), nullable=False, index=True)

    target_id: Mapped[int] = mapped_column(nullable=False)  # see decision 2
    target_email: Mapped[str] = mapped_column(String(255), nullable=False)

    detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
