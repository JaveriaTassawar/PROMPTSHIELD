"""Admin response bodies.

Task 65.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.auth import UserResponse


class AdminUserListResponse(BaseModel):
    """A page of registered accounts.

    `users` are `UserResponse` objects, reused rather than redefined.
    That model lists its fields explicitly (Task 50), so a sensitive
    column added to `User` later cannot leak through here -- and
    defining a second admin-specific model would create a second place
    to get that wrong.
    """

    users: list[UserResponse] = Field(default_factory=list)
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
