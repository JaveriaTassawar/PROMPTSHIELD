"""Learning progress endpoints.

Task 105. Test case TC-14 ("view learning progress") needs progress kept
per account, not in one browser's localStorage.

    GET /api/learning-progress            every module, with the caller's status
    PUT /api/learning-progress/{module}   set one module's status

FOUR DECISIONS:

1. THE MODULE LIST IS KNOWN TO THE SERVER.

   An unknown module id is 404, not a new row. Accepting any string would
   let a typo -- or a crafted request -- create progress for a module that
   does not exist, and the completed/total figures would stop meaning
   anything. The ids match frontend/src/config/learningModules.js, which
   derives them from the same sub-type names; a test pins the match.
   Task 104 serves the full module content from here.

2. UNTOUCHED MODULES ARE LISTED AS not_started WITHOUT CREATING ROWS.

   The GET fills the gaps in the response. Writing nine rows on a user's
   first visit would make "has this user opened the module?" -- the reason
   Task 49 stores not_started at all -- always answer yes.

3. ONE ROW PER USER PER MODULE, UPDATED IN PLACE.

   The model's unique constraint (Task 49) already forbids duplicates;
   the PUT upserts. Moving a completed module back to in_progress clears
   completed_at, as the model's CHECK constraint requires.

4. NO user_id PARAMETER.

   Same rule as history and profile: the account comes from the token, so
   one user reading or writing another's progress is unexpressible.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.progress import COMPLETED, LearningProgress
from app.models.subtype import SUBTYPE_NAMES
from app.models.user import User
from app.schemas.learning import (
    LearningProgressResponse,
    ModuleProgress,
    ProgressUpdate,
)

router = APIRouter(prefix="/api/learning-progress", tags=["learning"])


def _module_id(name: str) -> str:
    """'Persona Hijacking' -> 'persona-hijacking', as the frontend does."""
    return name.lower().replace(" ", "-")


# Learning Hub order: Safe Prompting first, then one module per sub-type.
MODULE_IDS: tuple[str, ...] = ("safe-prompting",) + tuple(
    _module_id(name) for name in SUBTYPE_NAMES
)


def _utc_now() -> datetime:
    """Naive UTC, matching what SQLite's CURRENT_TIMESTAMP stores in
    started_at -- so the two columns can be compared directly."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _as_utc(value: datetime | None) -> datetime | None:
    """Stored timestamps come back naive; they are UTC. Say so in the
    response, or the browser reads them as local time."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _to_out(module: str, row: LearningProgress | None) -> ModuleProgress:
    if row is None:
        return ModuleProgress(module=module, status="not_started")
    return ModuleProgress(
        module=module,
        status=row.comp_status,
        startedAt=_as_utc(row.started_at),
        completedAt=_as_utc(row.completed_at),
    )


@router.get(
    "",
    response_model=LearningProgressResponse,
    responses={401: {"description": "Missing or invalid token"}},
)
def get_progress(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> LearningProgressResponse:
    """The caller's status for every module, in Learning Hub order."""
    rows = {
        row.module_name: row
        for row in db.scalars(
            select(LearningProgress).where(LearningProgress.user_id == user.user_id)
        )
    }
    modules = [_to_out(module, rows.get(module)) for module in MODULE_IDS]
    return LearningProgressResponse(
        modules=modules,
        completed=sum(1 for m in modules if m.status == COMPLETED),
        total=len(modules),
    )


@router.put(
    "/{module}",
    response_model=ModuleProgress,
    responses={
        401: {"description": "Missing or invalid token"},
        404: {"description": "No such module"},
    },
)
def set_progress(
    module: str,
    payload: ProgressUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ModuleProgress:
    """Set one module's status for the caller. Idempotent."""
    if module not in MODULE_IDS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No such module.")

    row = db.scalar(
        select(LearningProgress).where(
            LearningProgress.user_id == user.user_id,
            LearningProgress.module_name == module,
        )
    )
    if row is None:
        row = LearningProgress(user_id=user.user_id, module_name=module)
        db.add(row)

    if payload.status == COMPLETED:
        # Timestamp first -- see LearningProgress.mark_complete.
        row.mark_complete(when=row.completed_at or _utc_now())
    else:
        # Both fields together, so the CHECK constraint never sees a
        # half-updated row.
        row.completed_at = None
        row.comp_status = payload.status

    db.commit()
    db.refresh(row)
    return _to_out(module, row)
