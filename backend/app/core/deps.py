"""Authentication and authorisation dependencies.

Task 54 (`get_current_user`) and Task 55 (`require_roles`). Every protected
endpoint from here on takes one of these.

FIVE DECISIONS:

1. THE USER IS LOADED FROM THE DATABASE, NOT READ FROM THE TOKEN.

   Task 52 noted the trade-off: the token carries `role`, so trusting it
   would save a query per request -- but a role change would then not take
   effect until the token expired. An admin demoted at 10:00 would keep
   admin rights until 11:00.

   This resolves it the safe way. One indexed primary-key lookup per
   request is cheap; a stale privilege is not. The `role` claim stays in
   the token for clients to read, but **the server never trusts it**.

2. A DELETED OR DEACTIVATED USER IS REJECTED EVEN WITH A VALID TOKEN.

   The signature only proves the token was issued by us. It says nothing
   about whether the account still exists or is still enabled. Without
   this check, deactivating an account would do nothing until the token
   expired -- which defeats the point of deactivating it.

3. EVERY FAILURE IS 401 WITH ONE MESSAGE.

   Missing header, malformed token, expired token, unknown user: all
   "not authenticated". Distinguishing them tells an attacker which of
   their forged tokens got furthest.

   The exception is the deactivated account, which is 403 -- the caller
   authenticated successfully and needs to know the problem is not their
   token. That mirrors the login endpoint.

4. require_roles IS A FACTORY, NOT A DEPENDENCY.

   `Depends(require_roles("admin"))` reads at the call site and keeps the
   allowed set next to the endpoint it guards, rather than in a separate
   table of route-to-role mappings that drifts out of date.

5. INSUFFICIENT ROLE IS 403, NOT 404.

   Some APIs hide protected routes behind a 404 so their existence is not
   revealed. Not done here: these routes are documented in the OpenAPI
   schema anyway, so a 404 would mislead a legitimate user without
   concealing anything from an attacker who read /docs.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.tokens import CLAIM_SESSION, CLAIM_SUBJECT, CLAIM_TOKEN_ID, decode_token
from app.models.revoked_token import RevokedToken
from app.models.user import User

# auto_error=False so a missing header reaches our handler and produces the
# same 401 as a bad token. With the default, FastAPI raises a 403 for a
# missing header, which is both the wrong code and a different shape of
# error for what is the same situation.
_bearer = HTTPBearer(auto_error=False)
# Public name for endpoints that need the raw token, e.g. logout (Task 102).
bearer_scheme = _bearer

NOT_AUTHENTICATED_DETAIL = "Not authenticated."
INACTIVE_ACCOUNT_DETAIL = "This account has been deactivated."
FORBIDDEN_DETAIL = "You do not have permission to perform this action."


# How stale last_seen_at may get before it is written again.
LAST_SEEN_EVERY = timedelta(minutes=1)

logger = logging.getLogger("promptshield.auth")


def _record_last_seen(db: Session, user: User) -> None:
    """Note that this account is in use, at most once a minute.

    Committed straight away: SQLite allows one writer, and holding this
    write open while the model runs would block every other request (defect
    D-09). If the database is busy the update is skipped -- it is never a
    reason to fail what the user asked for.
    """
    now = datetime.now(timezone.utc)
    seen = user.last_seen_at
    if seen is not None and seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    if seen is not None and now - seen < LAST_SEEN_EVERY:
        return
    try:
        db.execute(update(User).where(User.user_id == user.user_id).values(last_seen_at=now))
        db.commit()
    except OperationalError:
        db.rollback()
        logger.warning("Skipped a last-seen update: the database was busy")


def _unauthenticated() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=NOT_AUTHENTICATED_DETAIL,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the caller from the Authorization header.

    Raises 401 when the token is missing, malformed, expired, logged out
    or names a user who no longer exists; 403 when the account is
    deactivated.
    """
    if credentials is None or not credentials.credentials:
        raise _unauthenticated()

    claims = decode_token(credentials.credentials)
    if claims is None:
        raise _unauthenticated()
    try:
        user_id = int(claims[CLAIM_SUBJECT])
    except (ValueError, TypeError, KeyError):
        raise _unauthenticated() from None

    # Logged out (Task 102). A token with no id predates logout support
    # and could never be revoked, so it is refused too -- the user signs
    # in again and gets one that can.
    token_id = claims.get(CLAIM_TOKEN_ID)
    if not token_id or db.get(RevokedToken, token_id) is not None:
        raise _unauthenticated()

    # Loaded fresh -- see decision 1. The token's `role` claim is not
    # consulted.
    user = db.get(User, user_id)
    if user is None:
        # Valid signature, but the account is gone. Same 401: the token
        # is no longer usable and why is not the caller's business.
        raise _unauthenticated()

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=INACTIVE_ACCOUNT_DETAIL,
        )

    # Signed in before a password reset or a deactivation, or with a token
    # that belonged to an earlier account with this id.
    if claims.get(CLAIM_SESSION) != user.session_stamp:
        raise _unauthenticated()

    _record_last_seen(db, user)

    return user


def require_roles(*allowed: str):
    """Build a dependency that admits only the given roles.

        @router.get("/admin/users", dependencies=[Depends(require_roles("admin"))])

    The role is taken from the freshly-loaded user, so a demotion takes
    effect on the next request rather than at token expiry.
    """
    if not allowed:
        raise ValueError("require_roles needs at least one role")

    allowed_set = frozenset(allowed)

    def _dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_set:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=FORBIDDEN_DETAIL,
            )
        return user

    return _dependency


# Convenience for the commonest case. Task 64's admin endpoints use this.
require_admin = require_roles("admin")
