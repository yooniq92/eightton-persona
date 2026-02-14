"""Review Record entity for Persona system."""

from enum import Enum

from pydantic import Field

from eightton.entity.base import BaseEntity, PyObjectId


class ReviewDecision(str, Enum):
    """Review decision."""

    APPROVED = "approved"
    REJECTED = "rejected"


class ReviewSource(str, Enum):
    """Source of the review record."""

    PUSH_REVIEW = "push_review"
    PR_COMMENT = "pr_comment"
    CONVERSATION = "conversation"
    MANUAL = "manual"


class FeedbackCategory(str, Enum):
    """Feedback category for classification."""

    STYLE = "style"
    ARCHITECTURE = "architecture"
    SECURITY = "security"
    PERFORMANCE = "performance"
    NAMING = "naming"
    ERROR_HANDLING = "error_handling"
    TESTING = "testing"
    OTHER = "other"


class ReviewRecord(BaseEntity):
    """Review Record - diff + decision + feedback의 최소 저장 단위."""

    # 연결 정보
    repo: str = Field(..., description="GitHub repository (owner/repo)")
    session_id: PyObjectId | None = Field(default=None, description="Related work session ID")
    issue_id: str | None = Field(default=None, description="Related issue ID")
    subtask_id: str | None = Field(default=None, description="Related subtask ID")
    push_request_id: PyObjectId | None = Field(
        default=None, description="Related push request ID"
    )

    # 코드 변경
    file_paths: list[str] = Field(default_factory=list, description="Changed file paths")
    diff: str = Field(..., description="Actual diff content")
    diff_summary: str = Field(default="", description="LLM-generated diff summary")
    language: str | None = Field(default=None, description="Primary language")

    # 리뷰 결정
    decision: ReviewDecision = Field(..., description="Review decision")
    feedback: str = Field(..., description="Reviewer feedback text")
    feedback_category: FeedbackCategory = Field(
        default=FeedbackCategory.OTHER, description="Auto-classified category"
    )
    source: ReviewSource = Field(
        default=ReviewSource.PUSH_REVIEW, description="Source of this record"
    )

    # 메타
    reviewer_id: PyObjectId = Field(..., description="Reviewer user ID")
    tags: list[str] = Field(default_factory=list, description="Tags for filtering")

    # 벡터 임베딩
    embedding: list[float] | None = Field(default=None, description="Vector embedding")
