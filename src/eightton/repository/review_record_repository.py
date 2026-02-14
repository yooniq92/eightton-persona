"""Review Record repository."""

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorCollection

from eightton.entity.review_record import ReviewRecord
from eightton.repository.base import BaseRepository


class ReviewRecordRepository(BaseRepository[ReviewRecord]):
    """Review Record repository."""

    def __init__(self, collection: AsyncIOMotorCollection):
        super().__init__(collection, ReviewRecord)

    async def find_by_repo(
        self,
        repo: str,
        skip: int = 0,
        limit: int = 100,
    ) -> list[ReviewRecord]:
        """Find review records by repository."""
        return await self.find_many(
            {"repo": repo},
            skip=skip,
            limit=limit,
            sort=[("created_at", -1)],
        )

    async def find_by_repo_and_filters(
        self,
        repo: str,
        decision: str | None = None,
        category: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[ReviewRecord]:
        """Find review records with filters."""
        query: dict = {"repo": repo}
        if decision:
            query["decision"] = decision
        if category:
            query["feedback_category"] = category
        return await self.find_many(query, skip=skip, limit=limit, sort=[("created_at", -1)])

    async def find_by_file_paths(
        self,
        repo: str,
        file_paths: list[str],
        limit: int = 20,
    ) -> list[ReviewRecord]:
        """Find review records that touch any of the given file paths."""
        return await self.find_many(
            {"repo": repo, "file_paths": {"$in": file_paths}},
            limit=limit,
            sort=[("created_at", -1)],
        )

    async def find_by_session(self, session_id: str | ObjectId) -> list[ReviewRecord]:
        """Find review records for a session."""
        if isinstance(session_id, str):
            session_id = ObjectId(session_id)
        return await self.find_many(
            {"session_id": session_id},
            sort=[("created_at", -1)],
        )

    async def find_with_embeddings(
        self,
        repo: str,
        limit: int = 500,
    ) -> list[ReviewRecord]:
        """Find review records that have embeddings (for in-memory search)."""
        return await self.find_many(
            {"repo": repo, "embedding": {"$ne": None}},
            limit=limit,
            sort=[("created_at", -1)],
        )

    async def count_by_repo(self, repo: str) -> int:
        """Count review records for a repository."""
        return await self.count({"repo": repo})

    async def get_stats(self, repo: str) -> dict:
        """Get statistics for a repository."""
        pipeline = [
            {"$match": {"repo": repo}},
            {
                "$group": {
                    "_id": None,
                    "total": {"$sum": 1},
                    "approved": {
                        "$sum": {"$cond": [{"$eq": ["$decision", "approved"]}, 1, 0]}
                    },
                    "rejected": {
                        "$sum": {"$cond": [{"$eq": ["$decision", "rejected"]}, 1, 0]}
                    },
                }
            },
        ]
        result = await self._collection.aggregate(pipeline).to_list(length=1)
        if result:
            r = result[0]
            return {
                "total": r["total"],
                "approved": r["approved"],
                "rejected": r["rejected"],
                "approval_rate": r["approved"] / r["total"] if r["total"] > 0 else 0,
            }
        return {"total": 0, "approved": 0, "rejected": 0, "approval_rate": 0}

    async def get_category_stats(self, repo: str) -> list[dict]:
        """Get category-wise statistics."""
        pipeline = [
            {"$match": {"repo": repo}},
            {
                "$group": {
                    "_id": "$feedback_category",
                    "total": {"$sum": 1},
                    "approved": {
                        "$sum": {"$cond": [{"$eq": ["$decision", "approved"]}, 1, 0]}
                    },
                    "rejected": {
                        "$sum": {"$cond": [{"$eq": ["$decision", "rejected"]}, 1, 0]}
                    },
                }
            },
            {"$sort": {"total": -1}},
        ]
        results = await self._collection.aggregate(pipeline).to_list(length=50)
        return [
            {
                "category": r["_id"],
                "total": r["total"],
                "approved": r["approved"],
                "rejected": r["rejected"],
            }
            for r in results
        ]
