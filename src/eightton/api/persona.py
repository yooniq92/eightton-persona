"""Persona API router - review learning and context retrieval."""

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from eightton.api.dependencies import CurrentUserOrApiKey, PersonaServiceDep

router = APIRouter(prefix="/persona", tags=["persona"])


# ============================================================================
# Request/Response Models
# ============================================================================


class ReviewRecordCreateRequest(BaseModel):
    """Create a review record."""

    repo: str = Field(..., description="GitHub repository (owner/repo)")
    diff: str = Field(..., description="Diff content")
    decision: str = Field(..., description="approved or rejected")
    feedback: str = Field(..., description="Reviewer feedback")
    file_paths: list[str] = Field(default_factory=list, description="Changed file paths")
    source: str = Field(default="push_review", description="Record source")
    session_id: str | None = Field(default=None)
    issue_id: str | None = Field(default=None)
    subtask_id: str | None = Field(default=None)
    push_request_id: str | None = Field(default=None)
    tags: list[str] = Field(default_factory=list)
    language: str | None = Field(default=None)


class ReviewRecordResponse(BaseModel):
    """Review record response."""

    id: str
    repo: str
    file_paths: list[str]
    diff_summary: str
    decision: str
    feedback: str
    feedback_category: str
    source: str
    tags: list[str]
    created_at: str


class ContextQueryRequest(BaseModel):
    """Context query request."""

    repo: str = Field(..., description="Target repository")
    diff: str | None = Field(default=None, description="Current diff")
    file_paths: list[str] | None = Field(default=None, description="File paths being worked on")
    description: str | None = Field(default=None, description="Description of current work")
    max_results: int = Field(default=10, ge=1, le=50, description="Max examples to return")
    include_rules: bool = Field(default=True, description="Include matching rules")


class RuleCreateRequest(BaseModel):
    """Create a manual rule."""

    repo: str = Field(..., description="Target repository")
    rule_text: str = Field(..., description="Rule text in natural language")
    description: str = Field(default="", description="Detailed description")
    category: str = Field(default="other", description="Rule category")
    apply_to_patterns: list[str] = Field(default_factory=list, description="File glob patterns")


class RuleUpdateRequest(BaseModel):
    """Update a rule."""

    rule_text: str | None = None
    description: str | None = None
    category: str | None = None
    apply_to_patterns: list[str] | None = None


class RuleResponse(BaseModel):
    """Rule response."""

    id: str
    repo: str
    rule_text: str
    description: str
    category: str
    confidence: float
    apply_to_patterns: list[str]
    source_count: int
    active: bool
    created_at: str


class RuleExtractRequest(BaseModel):
    """Rule extraction request."""

    repo: str = Field(..., description="Target repository")
    category: str | None = Field(default=None, description="Optional category filter")


# ============================================================================
# Helpers
# ============================================================================


def _record_to_response(record) -> ReviewRecordResponse:
    return ReviewRecordResponse(
        id=str(record.id),
        repo=record.repo,
        file_paths=record.file_paths,
        diff_summary=record.diff_summary,
        decision=record.decision.value if hasattr(record.decision, "value") else record.decision,
        feedback=record.feedback,
        feedback_category=(
            record.feedback_category.value
            if hasattr(record.feedback_category, "value")
            else record.feedback_category
        ),
        source=record.source.value if hasattr(record.source, "value") else record.source,
        tags=record.tags,
        created_at=record.created_at.isoformat(),
    )


def _rule_to_response(rule) -> RuleResponse:
    return RuleResponse(
        id=str(rule.id),
        repo=rule.repo,
        rule_text=rule.rule_text,
        description=rule.description,
        category=rule.category.value if hasattr(rule.category, "value") else rule.category,
        confidence=rule.confidence,
        apply_to_patterns=rule.apply_to_patterns,
        source_count=len(rule.source_record_ids),
        active=rule.active,
        created_at=rule.created_at.isoformat(),
    )


# ============================================================================
# Review Records Endpoints
# ============================================================================


@router.post("/records", response_model=ReviewRecordResponse, status_code=status.HTTP_201_CREATED)
async def create_review_record(
    request: ReviewRecordCreateRequest,
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
):
    """Record a review (diff + decision + feedback). Embedding auto-generated."""
    record = await persona_service.record_review(
        repo=request.repo,
        diff=request.diff,
        decision=request.decision,
        feedback=request.feedback,
        reviewer_id=str(current_user.id),
        file_paths=request.file_paths,
        source=request.source,
        session_id=request.session_id,
        issue_id=request.issue_id,
        subtask_id=request.subtask_id,
        push_request_id=request.push_request_id,
        tags=request.tags,
        language=request.language,
    )
    return _record_to_response(record)


@router.get("/records", response_model=list[ReviewRecordResponse])
async def list_review_records(
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
    repo: str = Query(..., description="Repository filter"),
    decision: str | None = Query(default=None, description="Filter: approved/rejected"),
    category: str | None = Query(default=None, description="Filter: feedback category"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
):
    """List review records with optional filters."""
    records = await persona_service.list_records(
        repo=repo, decision=decision, category=category, skip=skip, limit=limit
    )
    return [_record_to_response(r) for r in records]


@router.get("/records/{record_id}", response_model=ReviewRecordResponse)
async def get_review_record(
    record_id: str,
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
):
    """Get a review record by ID."""
    record = await persona_service.get_record(record_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")
    return _record_to_response(record)


@router.delete("/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_review_record(
    record_id: str,
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
):
    """Delete a review record."""
    deleted = await persona_service.delete_record(record_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")


# ============================================================================
# Context Endpoint (Core RAG)
# ============================================================================


@router.post("/context")
async def search_context(
    request: ContextQueryRequest,
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
):
    """Search for relevant past reviews and rules (RAG).

    This is the core endpoint. Given a diff, file paths, or description,
    returns relevant past review examples and applicable rules.
    """
    context = await persona_service.search_context(
        repo=request.repo,
        diff=request.diff,
        file_paths=request.file_paths,
        description=request.description,
        max_results=request.max_results,
        include_rules=request.include_rules,
    )
    return context.to_dict()


# ============================================================================
# Rules Endpoints
# ============================================================================


@router.get("/rules", response_model=list[RuleResponse])
async def list_rules(
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
    repo: str = Query(..., description="Repository filter"),
    category: str | None = Query(default=None, description="Category filter"),
    active_only: bool = Query(default=True, description="Only active rules"),
):
    """List persona rules."""
    rules = await persona_service.list_rules(
        repo=repo, category=category, active_only=active_only
    )
    return [_rule_to_response(r) for r in rules]


@router.post("/rules", response_model=RuleResponse, status_code=status.HTTP_201_CREATED)
async def create_rule(
    request: RuleCreateRequest,
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
):
    """Manually create a persona rule."""
    rule = await persona_service.create_rule(
        repo=request.repo,
        rule_text=request.rule_text,
        description=request.description,
        category=request.category,
        apply_to_patterns=request.apply_to_patterns,
    )
    return _rule_to_response(rule)


@router.post("/rules/extract", response_model=list[RuleResponse])
async def extract_rules(
    request: RuleExtractRequest,
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
):
    """Extract rules from accumulated review records using LLM."""
    rules = await persona_service.extract_rules(
        repo=request.repo,
        category=request.category,
    )
    return [_rule_to_response(r) for r in rules]


@router.put("/rules/{rule_id}", response_model=RuleResponse)
async def update_rule(
    rule_id: str,
    request: RuleUpdateRequest,
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
):
    """Update a persona rule."""
    rule = await persona_service.update_rule(
        rule_id=rule_id,
        rule_text=request.rule_text,
        description=request.description,
        category=request.category,
        apply_to_patterns=request.apply_to_patterns,
    )
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")
    return _rule_to_response(rule)


@router.patch("/rules/{rule_id}/toggle", response_model=RuleResponse)
async def toggle_rule(
    rule_id: str,
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
):
    """Toggle a rule's active status."""
    rule = await persona_service.toggle_rule(rule_id)
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")
    return _rule_to_response(rule)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(
    rule_id: str,
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
):
    """Delete a persona rule."""
    deleted = await persona_service.delete_rule(rule_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")


# ============================================================================
# Statistics Endpoint
# ============================================================================


@router.get("/stats")
async def get_persona_stats(
    current_user: CurrentUserOrApiKey,
    persona_service: PersonaServiceDep,
    repo: str = Query(..., description="Repository"),
):
    """Get persona statistics for a repository."""
    return await persona_service.get_stats(repo)
