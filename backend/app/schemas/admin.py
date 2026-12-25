"""Admin response bodies.

Task 65.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.models.user import USER_ROLES
from app.schemas.auth import UserResponse


def _as_utc(value: datetime) -> datetime:
    """SQLite returns times without a zone. Say it is UTC, so a browser
    does not read it as local time -- five hours out in Pakistan."""
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]


class AdminUserRow(UserResponse):
    """One line of the users table: the account and how much it is used."""

    created_at: UtcDatetime
    lastSeenAt: UtcDatetime | None = None
    promptsSubmitted: int = 0
    attacksDetected: int = 0


class AdminUserListResponse(BaseModel):
    """A page of registered accounts.

    `users` extend `UserResponse` rather than redefining it. That model lists its fields explicitly (Task 50), so a sensitive
    column added to `User` later cannot leak through here -- and
    defining a second admin-specific model would create a second place
    to get that wrong.
    """

    users: list[AdminUserRow] = Field(default_factory=list)
    total: int
    limit: int
    offset: int
    hasMore: bool


class AdminAnalyticsResponse(BaseModel):
    """System-wide statistics for the admin panel (TC-12).

    Every user's analyses, counted the same way as the per-user dashboard
    (app/services/stats.py). Counts only -- no prompt text, so viewing
    analytics does not expose what individual users typed.
    """

    totalUsers: int
    activeUsers: int
    totalPrompts: int
    totalAnalyses: int
    totalAttacks: int
    countsByClass: dict[str, int] = Field(default_factory=dict)
    countsBySubtype: dict[str, int] = Field(default_factory=dict)
    countsBySeverity: dict[str, int] = Field(default_factory=dict)
    avgResponseTimeMs: float | None = None


# --- account management ----------------------------------------------------


class RecentAnalysis(BaseModel):
    at: UtcDatetime
    classification: str
    severity: str
    subtype: str | None = None


class AdminUserDetail(AdminUserRow):
    """One account and how much it has been used.

    Counts only. An admin can see that a user submitted 40 prompts, never
    what they typed.
    """

    simulationsStarted: int
    modulesCompleted: int
    lastPromptAt: UtcDatetime | None = None
    recentAnalyses: list[RecentAnalysis] = Field(default_factory=list)
    # So the UI can explain a refusal before the admin runs into it.
    isLastActiveAdmin: bool


class RoleUpdateRequest(BaseModel):
    role: Literal[USER_ROLES]


class StatusUpdateRequest(BaseModel):
    is_active: bool


class DeleteUserRequest(BaseModel):
    """The admin types the account's email to confirm. Checked here as well
    as in the UI, so a stray call cannot delete an account."""

    confirm_email: EmailStr


class DeleteUserResponse(BaseModel):
    detail: str = "Account deleted."


class PasswordResetIssued(BaseModel):
    """Shown once. The server keeps only a hash of the token."""

    token: str
    expires_at: UtcDatetime
    expires_in_minutes: int


class AuditLogEntry(BaseModel):
    audit_id: int
    created_at: UtcDatetime
    actor_email: str
    action: str
    target_email: str
    detail: str | None = None

    model_config = ConfigDict(from_attributes=True)


class AuditLogResponse(BaseModel):
    entries: list[AuditLogEntry] = Field(default_factory=list)
    total: int
    limit: int
    offset: int
    hasMore: bool


# --- live overview ---------------------------------------------------------


class UsersSummary(BaseModel):
    total: int
    deactivated: int
    newLast24h: int
    activeNow: int
    activeAdmins: int
    byRole: dict[str, int]


class LastDay(BaseModel):
    prompts: int
    previousPrompts: int
    attacks: int
    previousAttacks: int
    critical: int
    notAnalysed: int


class HourCounts(BaseModel):
    hour: datetime
    safe: int
    directJailbreak: int
    indirectInjection: int


class ActivityEvent(BaseModel):
    """One line of the live feed. Which fields are set depends on `kind`."""

    key: str
    kind: Literal["prompt", "joined", "simulation", "audit"]
    at: UtcDatetime
    actor: str | None = None  # null once the account has been deleted
    classification: str | None = None
    severity: str | None = None
    subtype: str | None = None
    action: str | None = None
    target: str | None = None
    detail: str | None = None


class AdminOverviewResponse(BaseModel):
    generatedAt: UtcDatetime
    users: UsersSummary
    last24h: LastDay
    series: list[HourCounts]
    events: list[ActivityEvent]
