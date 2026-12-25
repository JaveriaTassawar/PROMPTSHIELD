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

2. THE RESPONSE EXTENDS UserResponse, WHICH LISTS ITS FIELDS EXPLICITLY.

   Not a new model enumerating columns again. UserResponse was written
   in Task 50 to name its fields rather than serialise the ORM object,
   so a sensitive column added to User later cannot leak through any
   endpoint using it. Reusing it extends that guarantee here instead of
   creating a second place to get it wrong.

3. PAGINATED FROM THE START, NOT WHEN IT HURTS.

   An unpaginated admin list works for six users and times out for six
   thousand. Adding the cap later means changing a response shape the
   frontend already renders.

4. EVERY CHANGE IS AUDITED.

   Task 65 shipped a list only, because role changes, deletion and
   password resets need a record of who did what. That record now exists
   (app/models/audit_log.py). The rules these endpoints follow -- the last
   admin, your own account, one transaction -- are in
   app/services/admin_users.py.

5. THE GATE IS ON THE ROUTER, NOT ON EACH ENDPOINT.

   An endpoint added here later is admin-only without anyone having to
   remember it.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin
from app.models.analysis import AnalysisResult
from app.models.audit_log import AUDIT_ACTIONS, AuditLog
from app.models.progress import COMPLETED, LearningProgress
from app.models.prompt import Prompt
from app.models.simulation import SimulationSession
from app.models.subtype import AttackSubtype
from app.models.user import USER_ROLES, User, normalise_email
from app.schemas.admin import (
    AdminAnalyticsResponse,
    AdminOverviewResponse,
    AdminUserDetail,
    AdminUserListResponse,
    AdminUserRow,
    AuditLogEntry,
    AuditLogResponse,
    DeleteUserRequest,
    DeleteUserResponse,
    PasswordResetIssued,
    RecentAnalysis,
    RoleUpdateRequest,
    StatusUpdateRequest,
)
from app.schemas.auth import UserResponse
from app.services import admin_overview, admin_users, stats

router = APIRouter(
    prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)]
)

USER_NOT_FOUND_DETAIL = "No such user."
CONFIRMATION_MISMATCH_DETAIL = "The email you typed doesn't match this account."

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100


def _row(user: User, prompts: int, attacks: int) -> AdminUserRow:
    return AdminUserRow(
        **UserResponse.model_validate(user).model_dump(),
        lastSeenAt=user.last_seen_at,
        promptsSubmitted=prompts,
        attacksDetected=attacks,
    )


@router.get(
    "/overview",
    response_model=AdminOverviewResponse,
    responses={
        401: {"description": "Missing or invalid token"},
        403: {"description": "Caller is not an admin"},
    },
)
def overview(
    db: Session = Depends(get_db),
    range_name: Literal["24h", "7d", "30d"] = Query("24h", alias="range"),
) -> AdminOverviewResponse:
    """The live overview. The panel asks for this every few seconds."""
    now = datetime.now(timezone.utc)
    return AdminOverviewResponse(
        generatedAt=now,
        users=admin_overview.users_summary(db, now),
        last24h=admin_overview.last_day(db, now),
        series=admin_overview.hourly_series(db, now, range_name),
        events=admin_overview.activity_feed(db),
    )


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
    account_status: Literal["active", "inactive"] | None = Query(None, alias="status"),
    search: str | None = Query(None, max_length=255, description="Part of a name or email"),
    sort: Literal["newest", "last_active"] = Query("newest"),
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
    if account_status is not None:
        conditions.append(User.is_active.is_(account_status == "active"))
    if search and search.strip():
        conditions.append(admin_users.search_condition(search.strip()))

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
        .order_by(
            *([User.last_seen_at.desc().nulls_last()] if sort == "last_active" else []),
            User.created_at.desc(),
            User.user_id.desc(),
        )
        .limit(limit)
        .offset(offset)
    ).all()

    counts = admin_overview.prompt_counts(db, [user.user_id for user in rows])
    return AdminUserListResponse(
        users=[_row(user, *counts.get(user.user_id, (0, 0))) for user in rows],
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


# --- account management ----------------------------------------------------

_DOCS = {
    401: {"description": "Missing or invalid token"},
    403: {"description": "Caller is not an admin"},
    404: {"description": USER_NOT_FOUND_DETAIL},
}
_CHANGE_DOCS = {
    **_DOCS,
    409: {"description": "Your own account, or the last active admin"},
}


def _target(user_id: int, db: Session = Depends(get_db)) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, USER_NOT_FOUND_DETAIL)
    return user


def _apply(db: Session, action, *args):
    """Run one service action and commit it together with its audit row."""
    try:
        result = action(db, *args)
    except admin_users.ActionRefused as refused:
        raise HTTPException(status.HTTP_409_CONFLICT, str(refused)) from None
    db.commit()
    return result


@router.get("/users/{user_id}", response_model=AdminUserDetail, responses=_DOCS)
def get_user(user: User = Depends(_target), db: Session = Depends(get_db)) -> AdminUserDetail:
    """One account, with activity counts but no prompt text."""

    def count(model, *conditions) -> int:
        return (
            db.scalar(
                select(func.count())
                .select_from(model)
                .where(model.user_id == user.user_id, *conditions)
            )
            or 0
        )

    prompts, attacks = admin_overview.prompt_counts(db, [user.user_id]).get(user.user_id, (0, 0))
    recent = db.execute(
        select(
            AnalysisResult.analysed_at, AnalysisResult.prompt_type,
            AnalysisResult.severity_level, AttackSubtype.subtype_name,
        )
        .join(Prompt, Prompt.prompt_id == AnalysisResult.prompt_id)
        .outerjoin(AttackSubtype, AttackSubtype.analysis_id == AnalysisResult.analysis_id)
        .where(Prompt.user_id == user.user_id)
        .order_by(AnalysisResult.analysed_at.desc(), AnalysisResult.analysis_id.desc())
        .limit(5)
    )
    return AdminUserDetail(
        **_row(user, prompts, attacks).model_dump(),
        recentAnalyses=[
            RecentAnalysis(at=at, classification=label, severity=severity, subtype=subtype)
            for at, label, severity, subtype in recent
        ],
        simulationsStarted=count(SimulationSession),
        modulesCompleted=count(LearningProgress, LearningProgress.comp_status == COMPLETED),
        lastPromptAt=db.scalar(
            select(func.max(Prompt.submission_time)).where(Prompt.user_id == user.user_id)
        ),
        isLastActiveAdmin=(
            user.role == "admin"
            and user.is_active
            and admin_users.active_admin_count(db) == 1
        ),
    )


@router.patch("/users/{user_id}/role", response_model=UserResponse, responses=_CHANGE_DOCS)
def update_role(
    payload: RoleUpdateRequest,
    user: User = Depends(_target),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> User:
    """Change a role. Takes effect on the user's next request."""
    _apply(db, admin_users.change_role, admin, user, payload.role)
    return user


@router.patch("/users/{user_id}/status", response_model=UserResponse, responses=_CHANGE_DOCS)
def update_status(
    payload: StatusUpdateRequest,
    user: User = Depends(_target),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> User:
    """Deactivate or reactivate. Deactivating ends every session at once."""
    _apply(db, admin_users.set_active, admin, user, payload.is_active)
    return user


@router.delete("/users/{user_id}", response_model=DeleteUserResponse, responses=_CHANGE_DOCS)
def delete_user(
    payload: DeleteUserRequest,
    user: User = Depends(_target),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DeleteUserResponse:
    """Permanently delete an account. Its prompts are kept, unlinked."""
    if normalise_email(payload.confirm_email) != user.email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, CONFIRMATION_MISMATCH_DETAIL)
    _apply(db, admin_users.delete_user, admin, user)
    return DeleteUserResponse()


@router.post(
    "/users/{user_id}/password-reset",
    response_model=PasswordResetIssued,
    status_code=status.HTTP_201_CREATED,
    responses=_CHANGE_DOCS,
)
def issue_password_reset(
    response: Response,
    user: User = Depends(_target),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PasswordResetIssued:
    """Create a one-time link for the user to choose a new password.

    The admin passes the link on and never learns the password.
    """
    token, expires_at = _apply(db, admin_users.issue_reset, admin, user)
    response.headers["Cache-Control"] = "no-store"
    return PasswordResetIssued(
        token=token,
        expires_at=expires_at,
        expires_in_minutes=admin_users.RESET_LINK_MINUTES,
    )


@router.get(
    "/audit-log",
    response_model=AuditLogResponse,
    responses={401: _DOCS[401], 403: _DOCS[403]},
)
def audit_log(
    db: Session = Depends(get_db),
    limit: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(0, ge=0),
    action: Literal[AUDIT_ACTIONS] | None = Query(None),
) -> AuditLogResponse:
    """Sensitive actions, newest first. There is no endpoint to edit or
    delete an entry."""
    conditions = [AuditLog.action == action] if action else []
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conditions)) or 0
    rows = db.scalars(
        select(AuditLog)
        .where(*conditions)
        .order_by(AuditLog.audit_id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return AuditLogResponse(
        entries=[AuditLogEntry.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
        hasMore=(offset + len(rows)) < total,
    )
