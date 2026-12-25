"""What is happening right now, for the Admin Panel's live overview.

Every figure is read from the database when it is asked for. Nothing is
cached, estimated or filled in: a quiet system reports zeros.

NO PROMPT TEXT LEAVES HERE. The activity feed says who submitted a prompt
and how it was classified, never what it said.

Recent windows are "the last 24 hours" rather than "today", so they mean the
same thing whatever time zone the server and the admin are in.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.analysis import AnalysisResult
from app.models.audit_log import ADMIN_CREATED, AuditLog
from app.models.prompt import Prompt
from app.models.simulation import SimulationSession
from app.models.subtype import AttackSubtype
from app.models.user import USER_ROLES, User
from app.services import admin_users

# Someone counts as active now if they made a request this recently.
ACTIVE_NOW = timedelta(minutes=5)
DAY = timedelta(hours=24)
RANGES = {"24h": DAY, "7d": timedelta(days=7), "30d": timedelta(days=30)}
FEED_LENGTH = 20


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _count(db: Session, model, *conditions) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0


def users_summary(db: Session, now: datetime) -> dict:
    by_role = {role: 0 for role in USER_ROLES}
    by_role.update(db.execute(select(User.role, func.count()).group_by(User.role)).all())
    return {
        "total": sum(by_role.values()),
        "deactivated": _count(db, User, User.is_active.is_(False)),
        "newLast24h": _count(db, User, User.created_at >= now - DAY),
        "activeNow": _count(db, User, User.last_seen_at >= now - ACTIVE_NOW),
        "activeAdmins": admin_users.active_admin_count(db),
        "byRole": by_role,
    }


def last_day(db: Session, now: datetime) -> dict:
    """The last 24 hours, with the 24 before them to compare against."""

    def window(start: datetime, end: datetime) -> tuple[int, int]:
        prompts = _count(db, Prompt, Prompt.submission_time >= start, Prompt.submission_time < end)
        attacks = _count(
            db, AnalysisResult,
            AnalysisResult.analysed_at >= start, AnalysisResult.analysed_at < end,
            AnalysisResult.prompt_type != "Safe",
        )
        return prompts, attacks

    start = now - DAY
    prompts, attacks = window(start, now + timedelta(minutes=1))
    previous_prompts, previous_attacks = window(start - DAY, start)
    return {
        "prompts": prompts,
        "previousPrompts": previous_prompts,
        "attacks": attacks,
        "previousAttacks": previous_attacks,
        "critical": _count(
            db, AnalysisResult,
            AnalysisResult.analysed_at >= start, AnalysisResult.severity_level == "Critical",
        ),
        # Submitted but never classified, which is what happens while the
        # model is offline.
        "notAnalysed": db.scalar(
            select(func.count())
            .select_from(Prompt)
            .outerjoin(AnalysisResult, AnalysisResult.prompt_id == Prompt.prompt_id)
            .where(Prompt.submission_time >= start, AnalysisResult.analysis_id.is_(None))
        ) or 0,
    }


def hourly_series(db: Session, now: datetime, range_name: str) -> list[dict]:
    """Analyses per UTC hour and class. Hours with none are left out; the
    browser fills them in and groups hours into the admin's own days."""
    if db.get_bind().dialect.name == "sqlite":
        hour = func.strftime("%Y-%m-%dT%H:00:00Z", AnalysisResult.analysed_at)
    else:
        hour = func.to_char(
            func.timezone("UTC", AnalysisResult.analysed_at), 'YYYY-MM-DD"T"HH24:00:00"Z"'
        )
    # One extra day, so the first local day in the chart is complete.
    since = now - RANGES[range_name] - DAY
    keys = {
        "Safe": "safe",
        "Direct Jailbreak": "directJailbreak",
        "Indirect Injection": "indirectInjection",
    }
    hours: dict[str, dict] = {}
    for when, label, count in db.execute(
        select(hour, AnalysisResult.prompt_type, func.count())
        .where(AnalysisResult.analysed_at >= since)
        .group_by(hour, AnalysisResult.prompt_type)
    ):
        row = hours.setdefault(when, {"hour": when, **{key: 0 for key in keys.values()}})
        row[keys[label]] = count
    return [hours[when] for when in sorted(hours)]


def activity_feed(db: Session) -> list[dict]:
    """The newest events of every kind, merged. Each has a stable `key`, so
    the panel can tell a new event from one it has already shown."""
    events = [
        {
            "key": f"prompt-{prompt_id}", "kind": "prompt",
            "at": as_utc(analysed_at or submitted_at),
            "actor": name, "classification": label, "severity": severity, "subtype": subtype,
        }
        for prompt_id, submitted_at, name, analysed_at, label, severity, subtype in db.execute(
            select(
                Prompt.prompt_id, Prompt.submission_time, User.user_name,
                AnalysisResult.analysed_at, AnalysisResult.prompt_type,
                AnalysisResult.severity_level, AttackSubtype.subtype_name,
            )
            .select_from(Prompt)
            .outerjoin(User, User.user_id == Prompt.user_id)
            .outerjoin(AnalysisResult, AnalysisResult.prompt_id == Prompt.prompt_id)
            .outerjoin(AttackSubtype, AttackSubtype.analysis_id == AnalysisResult.analysis_id)
            .order_by(Prompt.prompt_id.desc())
            .limit(FEED_LENGTH)
        )
    ]
    events += [
        {"key": f"joined-{user.user_id}-{user.created_at.isoformat()}", "kind": "joined",
         "at": as_utc(user.created_at), "actor": user.user_name, "detail": user.role}
        for user in db.scalars(select(User).order_by(User.created_at.desc()).limit(FEED_LENGTH))
    ]
    events += [
        {"key": f"simulation-{sim_id}", "kind": "simulation", "at": as_utc(started),
         "actor": name, "detail": scenario}
        for sim_id, started, name, scenario in db.execute(
            select(
                SimulationSession.simulation_id, SimulationSession.start_time,
                User.user_name, SimulationSession.scenario_name,
            )
            .join(User, User.user_id == SimulationSession.user_id)
            .order_by(SimulationSession.simulation_id.desc())
            .limit(FEED_LENGTH)
        )
    ]
    events += [
        {"key": f"audit-{row.audit_id}", "kind": "audit", "at": as_utc(row.created_at),
         "actor": row.actor_email, "action": row.action, "target": row.target_email,
         "detail": row.detail}
        for row in db.scalars(
            select(AuditLog)
            .where(AuditLog.action != ADMIN_CREATED)  # already there as "joined"
            .order_by(AuditLog.audit_id.desc())
            .limit(FEED_LENGTH)
        )
    ]
    events.sort(key=lambda event: event["at"], reverse=True)
    return events[:FEED_LENGTH]


def prompt_counts(db: Session, user_ids: list[int]) -> dict[int, tuple[int, int]]:
    """{user_id: (prompts, attacks)} for one page of users, in one query."""
    rows = db.execute(
        select(
            Prompt.user_id,
            func.count(),
            func.count(AnalysisResult.analysis_id).filter(AnalysisResult.prompt_type != "Safe"),
        )
        .select_from(Prompt)
        .outerjoin(AnalysisResult, AnalysisResult.prompt_id == Prompt.prompt_id)
        .where(Prompt.user_id.in_(user_ids))
        .group_by(Prompt.user_id)
    )
    return {user_id: (prompts, attacks) for user_id, prompts, attacks in rows}
