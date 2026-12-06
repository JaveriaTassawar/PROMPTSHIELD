"""Learning progress request and response bodies.

Task 105. Status values are the LearningProgress model's own
(`not_started`, `in_progress`, `completed`) rather than a frontend-only
"done" flag, so the API can say "opened but not finished" -- the
distinction Task 49 stored a row for.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ProgressStatus = Literal["not_started", "in_progress", "completed"]


class ModuleProgress(BaseModel):
    """One module's progress for the caller."""

    module: str
    status: ProgressStatus
    # UTC, with an explicit offset, so the browser converts it correctly.
    startedAt: datetime | None = None
    completedAt: datetime | None = None


class LearningProgressResponse(BaseModel):
    """Every module, in Learning Hub order, including untouched ones."""

    modules: list[ModuleProgress] = Field(default_factory=list)
    completed: int = 0
    total: int = 0
    # completed x XP_PER_MODULE (services/tutorials.py).
    xp: int = 0


class ProgressUpdate(BaseModel):
    """Body of PUT /api/learning-progress/{module}."""

    status: ProgressStatus


class TutorialPractice(BaseModel):
    label: str
    text: str


class Tutorial(BaseModel):
    """One Learning Hub module (Task 104). Field names match
    frontend/src/config/learningModules.js."""

    id: str
    category: str
    categoryLabel: str
    title: str
    summary: str
    practice: TutorialPractice
    xp: int


class TutorialsResponse(BaseModel):
    tutorials: list[Tutorial] = Field(default_factory=list)
    total: int = 0
    # XP for completing one module -- see services/tutorials.py.
    xpPerModule: int = 0
