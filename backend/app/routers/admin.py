"""Admin endpoints.

Task 65. The first endpoint that legitimately returns other people's
data, which changes what needs care.

FOUR DECISIONS:

1. GATED BY require_admin, WHICH READS THE ROLE FROM THE DATABASE.

   Task 55 deliberately does not trust the token's `role` claim. That
   matters most here: a demoted admin's existing token would otherwise
   keep access to every user's record until it expired. The dependency
   re-reads the role per request, so revoking admin takes effect on the
   next call.

2. THE RESPONSE REUSES UserResponse, WHICH LISTS ITS FIELDS EXPLICITLY.

   Not a new model enumerating columns again. UserResponse was written
   in Task 50 to name its fields rather than serialise the ORM object,
   so a sensitive column added to User later cannot leak through any
   endpoint using it. Reusing it extends that guarantee here instead of
   creating a second place to get it wrong.

3. PAGINATED FROM THE START, NOT WHEN IT HURTS.

   An unpaginated admin list works for six users and times out for six
   thousand. Adding the cap later means changing a response shape the
   frontend already renders.

4. NO PASSWORD RESET, NO ROLE CHANGE, NO DELETE.

   The plan asks for a list. Those operations need an audit trail --
   who changed whose role, and when -- and inventing one here would be
   worse than leaving the gap visible. Flagged in the plan rather than
   half-built.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin
from app.models.user import USER_ROLES, User
from app.schemas.admin import AdminAnalyticsResponse, AdminUserListResponse
from app.schemas.auth import UserResponse
from app.services import stats

router = APIRouter(prefix="/api/admin", tags=["admin"])

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100


@router.get(
    "/users",
    response_model=AdminUserListResponse,
    responses={
        401: {"description": "Missing or invalid token"},
        403: {"description": "Caller is not an admin"},
    },
)
def list_users(
    db: Session = Depends(get_db),
    # The gate. See decision 1 -- the role comes from the database, not
    # from the token's claim.
    admin: User = Depends(require_admin),
    limit: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(0, ge=0),
    # Validated against USER_ROLES, not silently dropped: ignoring a typo
    # like ?role=admn would return EVERY user while the admin believes
    # the list is filtered.
    role: str | None = Query(None, pattern="^(" + "|".join(USER_ROLES) + ")$"),
    active_only: bool = Query(False),
) -> AdminUserListResponse:
    """Every registered account, newest first.

    403 for a non-admin, per Task 65 -- not a concealing 404. These
    routes appear in the OpenAPI schema anyway, so hiding them would
    mislead a legitimate user without concealing anything from anyone
    who read /docs.
    """
    conditions = []
    if role is not None:
        conditions.append(User.role == role)
    if active_only:
        conditions.append(User.is_active.is_(True))

    total = (
        db.scalar(select(func.count()).select_from(User).where(*conditions)) or 0
    )

    rows = db.scalars(
        select(User)
        .where(*conditions)
        # created_at then user_id: timestamps are second-resolution, so
        # same-second signups would otherwise paginate unstably and
        # skip or repeat rows between pages -- the same trap as
        # /api/history.
        .order_by(User.created_at.desc(), User.user_id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return AdminUserListResponse(
        users=[UserResponse.model_validate(u) for u in rows],
        total=total,
        limit=limit,
        offset=offset,
        hasMore=(offset + len(rows)) < total,
    )


@router.get(
    "/analytics",
    response_model=AdminAnalyticsResponse,
    responses={
        401: {"description": "Missing or invalid token"},
        403: {"description": "Caller is not an admin"},
    },
)
def system_analytics(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> AdminAnalyticsResponse:
    """Prompt statistics, attack counts and severity metrics across every
    user -- what SDS test case TC-12 expects an admin to see.

    Same gate as the users list: the role is re-read from the database,
    so a demoted admin is refused on the next request.
    """
    by_class = stats.counts_by_class(db)
    return AdminAnalyticsResponse(
        totalUsers=db.scalar(select(func.count()).select_from(User)) or 0,
        activeUsers=db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True))) or 0,
        totalPrompts=stats.total_prompts(db),
        totalAnalyses=stats.total_analyses(db),
        totalAttacks=sum(count for label, count in by_class.items() if label != "Safe"),
        countsByClass=by_class,
        countsBySubtype=stats.counts_by_subtype(db),
        countsBySeverity=stats.counts_by_severity(db),
        avgResponseTimeMs=stats.average_latency_ms(db),
    )
