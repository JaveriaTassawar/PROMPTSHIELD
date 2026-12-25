"""Tutorials endpoint.

Task 104. SDS §6.2: GET /api/tutorials, input "None", output "Tutorial
Content". The modules are reference content with nothing per-user in
them, so no sign-in is required; per-user progress is Task 105's
/api/learning-progress, which does require it.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.learning import TutorialsResponse
from app.services.tutorials import TUTORIALS, XP_PER_MODULE

router = APIRouter(prefix="/api", tags=["learning"])


@router.get("/tutorials", response_model=TutorialsResponse)
def list_tutorials() -> TutorialsResponse:
    """Every Learning Hub module, in Learning Hub order."""
    return TutorialsResponse(
        tutorials=list(TUTORIALS),
        total=len(TUTORIALS),
        xpPerModule=XP_PER_MODULE,
    )
