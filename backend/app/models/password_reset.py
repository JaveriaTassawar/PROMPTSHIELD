"""PasswordResetToken model: a one-time link that lets a user set a password.

Only the SHA-256 of the token is stored, so a copy of the database cannot
be used to reset anyone's password. A plain hash is enough here, unlike for
passwords: the token is 256 random bits, so there is nothing to guess.

A row is deleted when its link is used or replaced. That is what makes a
link single-use.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Naive UTC, like revoked_tokens.expires_at.
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    def __repr__(self) -> str:
        return f"PasswordResetToken(user_id={self.user_id})"
