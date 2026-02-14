"""User repository."""

from motor.motor_asyncio import AsyncIOMotorCollection

from eightton.entity.user import User
from eightton.repository.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """User repository."""

    def __init__(self, collection: AsyncIOMotorCollection):
        super().__init__(collection, User)

    async def find_by_github_id(self, github_id: str) -> User | None:
        """Find user by GitHub ID."""
        return await self.find_one({"github_id": github_id})

    async def find_by_github_username(self, username: str) -> User | None:
        """Find user by GitHub username."""
        return await self.find_one({"github_username": username})
