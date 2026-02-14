"""Persona Rule entity - patterns extracted from review records."""

from pydantic import Field

from eightton.entity.base import BaseEntity, PyObjectId
from eightton.entity.review_record import FeedbackCategory


class PersonaRule(BaseEntity):
    """Persona Rule - 축적된 리뷰에서 추출된 규칙/패턴."""

    repo: str = Field(..., description="Target repository (owner/repo)")
    rule_text: str = Field(..., description="Rule text in natural language")
    description: str = Field(default="", description="Detailed description")
    category: FeedbackCategory = Field(
        default=FeedbackCategory.OTHER, description="Rule category"
    )
    confidence: float = Field(
        default=0.0, ge=0.0, le=1.0, description="Confidence score based on source count"
    )
    apply_to_patterns: list[str] = Field(
        default_factory=list, description="File glob patterns this rule applies to"
    )
    source_record_ids: list[PyObjectId] = Field(
        default_factory=list, description="ReviewRecord IDs this rule was extracted from"
    )
    active: bool = Field(default=True, description="Whether this rule is active")

    # 벡터 임베딩
    embedding: list[float] | None = Field(default=None, description="Vector embedding")
