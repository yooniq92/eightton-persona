"""Persona Rule repository."""

from motor.motor_asyncio import AsyncIOMotorCollection

from eightton.entity.persona_rule import PersonaRule
from eightton.repository.base import BaseRepository


class PersonaRuleRepository(BaseRepository[PersonaRule]):
    """Persona Rule repository."""

    def __init__(self, collection: AsyncIOMotorCollection):
        super().__init__(collection, PersonaRule)

    async def find_by_repo(
        self,
        repo: str,
        active_only: bool = True,
        skip: int = 0,
        limit: int = 100,
    ) -> list[PersonaRule]:
        """Find rules for a repository."""
        query: dict = {"repo": repo}
        if active_only:
            query["active"] = True
        return await self.find_many(query, skip=skip, limit=limit, sort=[("confidence", -1)])

    async def find_by_repo_and_category(
        self,
        repo: str,
        category: str,
        active_only: bool = True,
    ) -> list[PersonaRule]:
        """Find rules by repository and category."""
        query: dict = {"repo": repo, "category": category}
        if active_only:
            query["active"] = True
        return await self.find_many(query, sort=[("confidence", -1)])

    async def find_with_embeddings(
        self,
        repo: str,
        active_only: bool = True,
        limit: int = 200,
    ) -> list[PersonaRule]:
        """Find rules that have embeddings (for in-memory search)."""
        query: dict = {"repo": repo, "embedding": {"$ne": None}}
        if active_only:
            query["active"] = True
        return await self.find_many(query, limit=limit, sort=[("confidence", -1)])

    async def toggle_active(self, rule_id: str) -> PersonaRule | None:
        """Toggle a rule's active status."""
        rule = await self.find_by_id(rule_id)
        if not rule:
            return None
        return await self.update(rule_id, {"active": not rule.active})
