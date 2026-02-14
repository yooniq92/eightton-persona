"""Persona context builder - assembles search results into structured context."""

import logging
from dataclasses import dataclass, field

from eightton.entity.persona_rule import PersonaRule
from eightton.entity.review_record import ReviewRecord

logger = logging.getLogger(__name__)


@dataclass
class RelevantExample:
    """A relevant past review example."""

    decision: str
    diff_summary: str
    feedback: str
    file_paths: list[str]
    similarity: float
    created_at: str


@dataclass
class Guideline:
    """An applicable rule/guideline."""

    rule: str
    category: str
    confidence: float
    source_count: int


@dataclass
class PersonaContext:
    """Assembled persona context to return to the agent."""

    guidelines: list[Guideline] = field(default_factory=list)
    relevant_examples: list[RelevantExample] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert to serializable dict."""
        return {
            "guidelines": [
                {
                    "rule": g.rule,
                    "category": g.category,
                    "confidence": g.confidence,
                    "source_count": g.source_count,
                }
                for g in self.guidelines
            ],
            "relevant_examples": [
                {
                    "decision": e.decision,
                    "diff_summary": e.diff_summary,
                    "feedback": e.feedback,
                    "file_paths": e.file_paths,
                    "similarity": round(e.similarity, 3),
                    "created_at": e.created_at,
                }
                for e in self.relevant_examples
            ],
            "warnings": self.warnings,
            "meta": self.meta,
        }


class PersonaContextBuilder:
    """Builds structured persona context from search results."""

    def assemble(
        self,
        records: list[tuple[ReviewRecord, float]],
        rules: list[tuple[PersonaRule, float]],
        max_results: int = 10,
    ) -> PersonaContext:
        """Assemble persona context from matched records and rules.

        Args:
            records: List of (ReviewRecord, similarity_score) tuples.
            rules: List of (PersonaRule, similarity_score) tuples.
            max_results: Maximum number of examples to include.

        Returns:
            Structured PersonaContext.
        """
        context = PersonaContext()

        # Build guidelines from rules
        for rule, score in rules:
            if score < 0.3:
                continue
            context.guidelines.append(
                Guideline(
                    rule=rule.rule_text,
                    category=rule.category.value if hasattr(rule.category, "value") else str(rule.category),
                    confidence=rule.confidence,
                    source_count=len(rule.source_record_ids),
                )
            )

        # Sort guidelines by confidence
        context.guidelines.sort(key=lambda g: g.confidence, reverse=True)

        # Build relevant examples from records
        seen_summaries: set[str] = set()
        for record, score in records[:max_results * 2]:
            if score < 0.3:
                continue
            # Deduplicate by summary
            summary_key = record.diff_summary[:100]
            if summary_key in seen_summaries:
                continue
            seen_summaries.add(summary_key)

            context.relevant_examples.append(
                RelevantExample(
                    decision=record.decision.value,
                    diff_summary=record.diff_summary,
                    feedback=record.feedback,
                    file_paths=record.file_paths,
                    similarity=score,
                    created_at=record.created_at.isoformat(),
                )
            )

            if len(context.relevant_examples) >= max_results:
                break

        # Generate warnings from high-similarity rejected records
        rejected_high_sim = [
            (r, s) for r, s in records
            if r.decision.value == "rejected" and s >= 0.7
        ]
        if rejected_high_sim:
            categories = {}
            for r, _ in rejected_high_sim:
                cat = r.feedback_category.value if hasattr(r.feedback_category, "value") else str(r.feedback_category)
                categories[cat] = categories.get(cat, 0) + 1

            for cat, count in sorted(categories.items(), key=lambda x: -x[1]):
                context.warnings.append(
                    f"Found {count} similar past rejection(s) in category '{cat}'. "
                    "Review the examples carefully."
                )

        # Meta information
        context.meta = {
            "records_matched": len(records),
            "rules_matched": len(rules),
            "examples_returned": len(context.relevant_examples),
            "guidelines_returned": len(context.guidelines),
            "warnings_count": len(context.warnings),
        }

        return context
