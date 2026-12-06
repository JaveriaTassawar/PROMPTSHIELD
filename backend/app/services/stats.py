"""Analysis statistics, for one user or for the whole system.

Testing Task 97 (TC-12: "Admin views dashboard analytics -- prompt
statistics, attack counts and severity metrics"). GET /api/dashboard
(per user) and GET /api/admin/analytics (everyone) count the same way
because they call the same functions here.

`user_id=None` means every user. Every count is seeded with zeros for the
full set of labels, so an absent category reads 0 rather than vanishing --
the same rule the dashboard has followed since Task 64.
"""

from __future__ import annotations

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models.analysis import PROMPT_TYPES, SEVERITY_LEVELS, AnalysisResult
from app.models.prompt import Prompt
from app.models.subtype import SUBTYPE_NAMES, AttackSubtype


def _scoped(query: Select, user_id: int | None) -> Select:
    return query if user_id is None else query.where(Prompt.user_id == user_id)


def counts_by_class(db: Session, user_id: int | None = None) -> dict[str, int]:
    counts = {label: 0 for label in PROMPT_TYPES}
    query = select(AnalysisResult.prompt_type, func.count()).join(Prompt)
    for label, count in db.execute(_scoped(query, user_id).group_by(AnalysisResult.prompt_type)):
        counts[label] = count
    return counts


def counts_by_subtype(db: Session, user_id: int | None = None) -> dict[str, int]:
    counts = {name: 0 for name in SUBTYPE_NAMES}
    query = (
        select(AttackSubtype.subtype_name, func.count())
        .join(AnalysisResult, AttackSubtype.analysis_id == AnalysisResult.analysis_id)
        .join(Prompt, AnalysisResult.prompt_id == Prompt.prompt_id)
    )
    for name, count in db.execute(_scoped(query, user_id).group_by(AttackSubtype.subtype_name)):
        counts[name] = count
    return counts


def counts_by_severity(db: Session, user_id: int | None = None) -> dict[str, int]:
    """Low / Medium / High / Critical -- the severity metrics TC-12 asks for."""
    counts = {level: 0 for level in SEVERITY_LEVELS}
    query = select(AnalysisResult.severity_level, func.count()).join(Prompt)
    for level, count in db.execute(_scoped(query, user_id).group_by(AnalysisResult.severity_level)):
        if level in counts:
            counts[level] = count
    return counts


def total_prompts(db: Session, user_id: int | None = None) -> int:
    query = select(func.count()).select_from(Prompt)
    return db.scalar(_scoped(query, user_id)) or 0


def total_analyses(db: Session, user_id: int | None = None) -> int:
    query = select(func.count()).select_from(AnalysisResult).join(Prompt)
    return db.scalar(_scoped(query, user_id)) or 0


def average_latency_ms(db: Session, user_id: int | None = None) -> float | None:
    query = select(func.avg(AnalysisResult.latency_ms)).join(Prompt).where(
        AnalysisResult.latency_ms.is_not(None)
    )
    value = db.scalar(_scoped(query, user_id))
    return round(float(value), 2) if value is not None else None
