"""User entity."""

from enum import Enum

from pydantic import Field

from eightton.entity.base import BaseEntity, PyObjectId


class UserRole(str, Enum):
    """User role in a part."""

    MEMBER = "member"
    LEADER = "leader"


class User(BaseEntity):
    """User entity - GitHub 연동 사용자."""

    github_id: str = Field(..., description="GitHub user ID")
    github_username: str = Field(..., description="GitHub username")
    github_token: str | None = Field(default=None, description="Encrypted GitHub token")
    github_avatar_url: str | None = Field(default=None, description="GitHub avatar URL")
    part_id: PyObjectId | None = Field(default=None, description="Part ID the user belongs to")
    role: UserRole = Field(default=UserRole.MEMBER, description="Role in the part")
