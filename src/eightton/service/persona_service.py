"""Persona service - core business logic for the learning review system."""

import logging

from eightton.entity.persona_rule import PersonaRule
from eightton.entity.review_record import FeedbackCategory, ReviewRecord
from eightton.repository.persona_rule_repository import PersonaRuleRepository
from eightton.repository.review_record_repository import ReviewRecordRepository
from eightton.service.embedding_service import EmbeddingService
from eightton.service.persona_context_builder import PersonaContext, PersonaContextBuilder
from eightton.service.vector_search import InMemoryVectorSearch, VectorSearchProvider

logger = logging.getLogger(__name__)


class PersonaService:
    """Persona service - record reviews, search context, extract rules."""

    def __init__(
        self,
        record_repository: ReviewRecordRepository,
        rule_repository: PersonaRuleRepository,
        embedding_service: EmbeddingService | None = None,
        vector_search: VectorSearchProvider | None = None,
        context_builder: PersonaContextBuilder | None = None,
    ):
        self._record_repo = record_repository
        self._rule_repo = rule_repository
        self._embedding = embedding_service or EmbeddingService()
        self._vector_search = vector_search or InMemoryVectorSearch()
        self._context_builder = context_builder or PersonaContextBuilder()

    # ========================================================================
    # Record Management
    # ========================================================================

    async def record_review(
        self,
        repo: str,
        diff: str,
        decision: str,
        feedback: str,
        reviewer_id: str,
        file_paths: list[str] | None = None,
        source: str = "push_review",
        session_id: str | None = None,
        issue_id: str | None = None,
        subtask_id: str | None = None,
        push_request_id: str | None = None,
        tags: list[str] | None = None,
        language: str | None = None,
    ) -> ReviewRecord:
        """Record a review with auto-generated summary, classification, and embedding.

        This is the main entry point for storing HITL review results.
        """
        # 1. Summarize the diff
        diff_summary = await self._embedding.summarize_diff(diff)

        # 2. Classify the feedback
        category = await self._embedding.classify_feedback(feedback)

        # 3. Generate embedding from summary + feedback
        embed_text = f"{diff_summary}\n\nFeedback: {feedback}"
        embedding = await self._embedding.generate(embed_text)

        # 4. Build and save the record
        record = ReviewRecord(
            repo=repo,
            session_id=session_id,
            issue_id=issue_id,
            subtask_id=subtask_id,
            push_request_id=push_request_id,
            file_paths=file_paths or [],
            diff=diff,
            diff_summary=diff_summary,
            language=language,
            decision=decision,
            feedback=feedback,
            feedback_category=category,
            source=source,
            reviewer_id=reviewer_id,
            tags=tags or [],
            embedding=embedding,
        )

        saved = await self._record_repo.insert(record)
        logger.info(
            "Recorded review: repo=%s decision=%s category=%s",
            repo, decision, category,
        )
        return saved

    async def get_record(self, record_id: str) -> ReviewRecord | None:
        """Get a review record by ID."""
        return await self._record_repo.find_by_id(record_id)

    async def list_records(
        self,
        repo: str,
        decision: str | None = None,
        category: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[ReviewRecord]:
        """List review records with optional filters."""
        return await self._record_repo.find_by_repo_and_filters(
            repo=repo, decision=decision, category=category, skip=skip, limit=limit
        )

    async def delete_record(self, record_id: str) -> bool:
        """Delete a review record."""
        return await self._record_repo.delete(record_id)

    # ========================================================================
    # Context Search (RAG)
    # ========================================================================

    async def search_context(
        self,
        repo: str,
        diff: str | None = None,
        file_paths: list[str] | None = None,
        description: str | None = None,
        max_results: int = 10,
        include_rules: bool = True,
    ) -> PersonaContext:
        """Search for relevant past reviews and rules (RAG pipeline).

        This is the core value of the Persona system.

        Args:
            repo: Target repository.
            diff: Current diff to find similar reviews for.
            file_paths: File paths being worked on.
            description: Description of the current work.
            max_results: Maximum number of examples to return.
            include_rules: Whether to include matching rules.

        Returns:
            PersonaContext with guidelines, examples, and warnings.
        """
        # 1. Build query text
        query_parts = []
        if diff:
            # Summarize diff for query (reuse summarizer for consistency)
            diff_summary = await self._embedding.summarize_diff(diff)
            query_parts.append(diff_summary)
        if description:
            query_parts.append(description)
        if file_paths:
            query_parts.append(f"Files: {', '.join(file_paths)}")

        if not query_parts:
            return PersonaContext(meta={"error": "No query input provided"})

        query_text = "\n".join(query_parts)

        # 2. Generate query embedding
        query_embedding = await self._embedding.generate(query_text)

        # 3. Vector search on review records
        all_records = await self._record_repo.find_with_embeddings(repo, limit=500)
        record_vectors = [
            (str(r.id), r.embedding)
            for r in all_records
            if r.embedding is not None
        ]

        search_results = await self._vector_search.search(
            query_embedding, record_vectors, top_k=max_results * 3
        )

        # Map back to records with scores
        record_map = {str(r.id): r for r in all_records}
        scored_records: list[tuple[ReviewRecord, float]] = []
        for result in search_results:
            record = record_map.get(result.doc_id)
            if record:
                scored_records.append((record, result.score))

        # 4. Boost scores for file path matches
        if file_paths:
            path_set = set(file_paths)
            for i, (record, score) in enumerate(scored_records):
                overlap = len(set(record.file_paths) & path_set)
                if overlap > 0:
                    # Boost by 0.15 per matching file path, capped at 0.3
                    boost = min(overlap * 0.15, 0.3)
                    scored_records[i] = (record, min(score + boost, 1.0))

            # Also include file-path-only matches not found by vector search
            vector_ids = {r.doc_id for r in search_results}
            path_records = await self._record_repo.find_by_file_paths(repo, file_paths, limit=10)
            for pr in path_records:
                if str(pr.id) not in vector_ids:
                    scored_records.append((pr, 0.5))  # base score for path match

        # Re-sort by score
        scored_records.sort(key=lambda x: x[1], reverse=True)

        # 5. Search rules
        scored_rules: list[tuple[PersonaRule, float]] = []
        if include_rules:
            all_rules = await self._rule_repo.find_with_embeddings(repo, active_only=True)
            rule_vectors = [
                (str(r.id), r.embedding)
                for r in all_rules
                if r.embedding is not None
            ]

            if rule_vectors:
                rule_results = await self._vector_search.search(
                    query_embedding, rule_vectors, top_k=10
                )
                rule_map = {str(r.id): r for r in all_rules}
                for result in rule_results:
                    rule = rule_map.get(result.doc_id)
                    if rule:
                        scored_rules.append((rule, result.score))

        # 6. Assemble context
        context = self._context_builder.assemble(
            records=scored_records,
            rules=scored_rules,
            max_results=max_results,
        )

        # Add search metadata
        context.meta["total_records_searched"] = len(all_records)

        return context

    # ========================================================================
    # Rule Management
    # ========================================================================

    async def extract_rules(
        self,
        repo: str,
        category: str | None = None,
    ) -> list[PersonaRule]:
        """Extract rules from accumulated review records using LLM.

        Args:
            repo: Target repository.
            category: Optional category filter.

        Returns:
            List of newly created PersonaRule entities.
        """
        # 1. Load relevant records
        records = await self._record_repo.find_by_repo_and_filters(
            repo=repo, category=category, limit=200
        )

        if len(records) < 3:
            logger.info(
                "Not enough records to extract rules: repo=%s count=%d",
                repo, len(records),
            )
            return []

        # 2. Format records for LLM
        records_text = self._format_records_for_extraction(records)

        # 3. Call LLM for extraction
        raw_rules = await self._embedding.extract_rules(records_text, repo)

        # 4. Save each rule with embedding
        created_rules: list[PersonaRule] = []
        for raw in raw_rules:
            rule_text = raw.get("rule_text", "")
            if not rule_text:
                continue

            # Generate embedding for the rule
            embedding = await self._embedding.generate(rule_text)

            # Map category
            raw_category = raw.get("category", "other")
            try:
                cat = FeedbackCategory(raw_category)
            except ValueError:
                cat = FeedbackCategory.OTHER

            rule = PersonaRule(
                repo=repo,
                rule_text=rule_text,
                description=raw.get("description", ""),
                category=cat,
                confidence=min(len(records) / 20, 1.0),  # Scale by record count
                apply_to_patterns=raw.get("apply_to_patterns", []),
                source_record_ids=[r.id for r in records if r.id],
                active=True,
                embedding=embedding,
            )

            saved = await self._rule_repo.insert(rule)
            created_rules.append(saved)

        logger.info(
            "Extracted %d rules from %d records for repo=%s",
            len(created_rules), len(records), repo,
        )
        return created_rules

    async def create_rule(
        self,
        repo: str,
        rule_text: str,
        description: str = "",
        category: str = "other",
        apply_to_patterns: list[str] | None = None,
    ) -> PersonaRule:
        """Manually create a persona rule."""
        embedding = await self._embedding.generate(rule_text)

        try:
            cat = FeedbackCategory(category)
        except ValueError:
            cat = FeedbackCategory.OTHER

        rule = PersonaRule(
            repo=repo,
            rule_text=rule_text,
            description=description,
            category=cat,
            confidence=1.0,  # Manual rules get full confidence
            apply_to_patterns=apply_to_patterns or [],
            source_record_ids=[],
            active=True,
            embedding=embedding,
        )

        return await self._rule_repo.insert(rule)

    async def list_rules(
        self,
        repo: str,
        category: str | None = None,
        active_only: bool = True,
    ) -> list[PersonaRule]:
        """List persona rules."""
        if category:
            return await self._rule_repo.find_by_repo_and_category(
                repo, category, active_only=active_only
            )
        return await self._rule_repo.find_by_repo(repo, active_only=active_only)

    async def update_rule(
        self,
        rule_id: str,
        rule_text: str | None = None,
        description: str | None = None,
        category: str | None = None,
        apply_to_patterns: list[str] | None = None,
    ) -> PersonaRule | None:
        """Update a persona rule."""
        update_data: dict = {}
        if rule_text is not None:
            update_data["rule_text"] = rule_text
            # Re-generate embedding
            update_data["embedding"] = await self._embedding.generate(rule_text)
        if description is not None:
            update_data["description"] = description
        if category is not None:
            update_data["category"] = category
        if apply_to_patterns is not None:
            update_data["apply_to_patterns"] = apply_to_patterns

        if not update_data:
            return await self._rule_repo.find_by_id(rule_id)

        return await self._rule_repo.update(rule_id, update_data)

    async def toggle_rule(self, rule_id: str) -> PersonaRule | None:
        """Toggle a rule's active status."""
        return await self._rule_repo.toggle_active(rule_id)

    async def delete_rule(self, rule_id: str) -> bool:
        """Delete a persona rule."""
        return await self._rule_repo.delete(rule_id)

    # ========================================================================
    # Statistics
    # ========================================================================

    async def get_stats(self, repo: str) -> dict:
        """Get persona statistics for a repository."""
        record_stats = await self._record_repo.get_stats(repo)
        category_stats = await self._record_repo.get_category_stats(repo)
        rule_count = await self._rule_repo.count({"repo": repo, "active": True})

        return {
            "records": record_stats,
            "categories": category_stats,
            "active_rules": rule_count,
        }

    # ========================================================================
    # Private Helpers
    # ========================================================================

    def _format_records_for_extraction(self, records: list[ReviewRecord]) -> str:
        """Format review records as text for LLM rule extraction."""
        lines: list[str] = []
        for r in records[:50]:  # Limit to 50 most recent
            lines.append(
                f"[{r.decision.value.upper()}] "
                f"Files: {', '.join(r.file_paths[:3])}\n"
                f"  Summary: {r.diff_summary}\n"
                f"  Feedback: {r.feedback}\n"
                f"  Category: {r.feedback_category.value if hasattr(r.feedback_category, 'value') else r.feedback_category}\n"
            )
        return "\n".join(lines)
