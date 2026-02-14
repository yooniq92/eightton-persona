"""Embedding service for generating and searching vector embeddings."""

import logging

from openai import AsyncOpenAI

from eightton.config import settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Generates vector embeddings via OpenAI API."""

    def __init__(self) -> None:
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)
        self._model = settings.openai_embedding_model

    async def generate(self, text: str) -> list[float]:
        """Generate embedding for a single text.

        Args:
            text: Text to embed. Will be truncated if too long.

        Returns:
            Embedding vector (1536 dimensions for text-embedding-3-small).
        """
        # Truncate to ~8000 tokens (~32000 chars) to stay within model limits
        truncated = text[:32000]
        try:
            response = await self._client.embeddings.create(
                model=self._model,
                input=truncated,
            )
            return response.data[0].embedding
        except Exception:
            logger.exception("Failed to generate embedding")
            raise

    async def generate_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts.

        Args:
            texts: Texts to embed.

        Returns:
            List of embedding vectors.
        """
        truncated = [t[:32000] for t in texts]
        try:
            response = await self._client.embeddings.create(
                model=self._model,
                input=truncated,
            )
            return [item.embedding for item in response.data]
        except Exception:
            logger.exception("Failed to generate batch embeddings")
            raise

    async def summarize_diff(self, diff: str) -> str:
        """Summarize a diff using LLM.

        Args:
            diff: Raw diff content.

        Returns:
            Concise summary of what the diff changes.
        """
        try:
            response = await self._client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a code review assistant. "
                            "Summarize the following diff in 2-3 sentences. "
                            "Focus on WHAT was changed and WHY (the intent). "
                            "Be concise and specific. Reply in the same language "
                            "as any comments in the diff, or English if none."
                        ),
                    },
                    {"role": "user", "content": diff[:16000]},
                ],
                max_tokens=200,
                temperature=0,
            )
            return response.choices[0].message.content or ""
        except Exception:
            logger.exception("Failed to summarize diff")
            return ""

    async def classify_feedback(self, feedback: str) -> str:
        """Classify feedback into a category.

        Args:
            feedback: Reviewer feedback text.

        Returns:
            Category string matching FeedbackCategory enum values.
        """
        categories = [
            "style", "architecture", "security", "performance",
            "naming", "error_handling", "testing", "other",
        ]
        try:
            response = await self._client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Classify the following code review feedback into exactly one category. "
                            f"Categories: {', '.join(categories)}. "
                            "Reply with only the category name, nothing else."
                        ),
                    },
                    {"role": "user", "content": feedback[:2000]},
                ],
                max_tokens=20,
                temperature=0,
            )
            result = (response.choices[0].message.content or "other").strip().lower()
            return result if result in categories else "other"
        except Exception:
            logger.exception("Failed to classify feedback")
            return "other"

    async def extract_rules(
        self, records_text: str, repo: str
    ) -> list[dict]:
        """Extract rules/patterns from accumulated review records.

        Args:
            records_text: Formatted review records text.
            repo: Repository name for context.

        Returns:
            List of extracted rules as dicts with rule_text, description, category,
            apply_to_patterns fields.
        """
        try:
            response = await self._client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are analyzing code review history to extract consistent "
                            "rules and patterns. From the following review records, extract "
                            "actionable rules that the team follows.\n\n"
                            "For each rule, provide:\n"
                            "- rule_text: A clear, actionable rule statement\n"
                            "- description: Detailed explanation\n"
                            "- category: One of [style, architecture, security, performance, "
                            "naming, error_handling, testing, other]\n"
                            "- apply_to_patterns: File glob patterns where this rule applies "
                            "(e.g., ['*.py', 'api/*.py'])\n\n"
                            "Return as a JSON array. Only extract rules with clear evidence "
                            "(at least 2 supporting records). "
                            "Reply with ONLY the JSON array, no markdown."
                        ),
                    },
                    {"role": "user", "content": f"Repository: {repo}\n\n{records_text[:12000]}"},
                ],
                max_tokens=2000,
                temperature=0,
            )
            import json

            content = response.choices[0].message.content or "[]"
            # Strip markdown code fence if present
            content = content.strip()
            if content.startswith("```"):
                content = content.split("\n", 1)[1] if "\n" in content else content[3:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()
            return json.loads(content)
        except Exception:
            logger.exception("Failed to extract rules")
            return []
