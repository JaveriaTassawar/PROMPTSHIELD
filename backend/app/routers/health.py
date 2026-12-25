"""Health endpoint.

Task 38. `GET /health` is what the frontend dev server, a deploy check and
Task 66's smoke test all hit to answer one question: is the API up?

It deliberately reports *more* than "ok" — whether a model path is
configured, and which database backend is in use. Those are the two things
most likely to be misconfigured on a new machine, and finding out here beats
discovering it when Task 56 returns a 500.

It does NOT load the model: loading a 268 MB checkpoint per probe would make
it useless.

It DOES run one tiny query, so the Admin Panel can show whether the database
really answers. The result is reported in the body and never changes the
status code: `status: ok` means the API is up, and stays true when the
database or the model is not. The three are separate facts.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import User
from app.services import classifier as classifier_service

router = APIRouter(tags=["health"])
logger = logging.getLogger("promptshield.health")


def _database_available(db: Session) -> bool:
    """True if a real table can be read, which also catches a database that
    was never migrated."""
    try:
        db.execute(select(User.user_id).limit(1)).first()
        return True
    except SQLAlchemyError:
        # The reason goes to the log. It can contain the database address,
        # and this endpoint is public.
        logger.exception("Health check could not read the database")
        return False


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    """Liveness check. One small database read, no model load."""
    settings = get_settings()

    return {
        "status": "ok",
        "service": "promptshield-api",
        "environment": settings.environment,
        "database": "sqlite" if settings.is_sqlite else "postgresql",
        "database_available": _database_available(db),
        # Reported so a misconfigured deployment is visible before the first
        # /api/analyze-prompt call rather than after it.
        "model_configured": bool(settings.model_path),
        # Actually importable and loadable, not merely configured --
        # a path pointing at nothing would otherwise look healthy.
        "model_available": classifier_service.is_available(),
        "subtype_model_configured": bool(settings.subtype_model_path),
    }
