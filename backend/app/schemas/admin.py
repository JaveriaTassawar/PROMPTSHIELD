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
