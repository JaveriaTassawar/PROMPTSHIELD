"""RevokedToken model.

Task 102. JWTs are stateless: once signed, a token is valid until it
expires, and "logging out" in the browser only forgets it -- a copy taken
from the network tab or a shared machine keeps working for up to an hour.

Logout records the token's id (`jti`) here, and get_current_user refuses
any token whose id is listed.

TWO DECISIONS:

1. ONE ROW PER LOGGED-OUT TOKEN, NOT A PER-USER "LOGGED OUT AT" STAMP.

   A per-user stamp would sign the user out everywhere when they log out
   anywhere. Revoking the one token matches what "log out" means on the
   device the user is holding.

2. ROWS CARRY THE TOKEN'S EXPIRY, AND EXPIRED ROWS ARE DELETED.

   Once a token has expired it is rejected anyway, so its row is dead
   weight. Logout prunes them, which keeps the table about as small as
   the number of tokens logged out in the last hour.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    # The token's `jti` claim: 32 hex characters (uuid4).
    jti: Mapped[str] = mapped_column(String(64), primary_key=True)

    # Cascades: a deleted account's tokens fail anyway (no such user).
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Naive UTC, copied from the token's `exp`. Indexed for the prune.
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)

    revoked_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"RevokedToken(jti={self.jti!r}, user_id={self.user_id})"
