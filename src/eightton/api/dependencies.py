"""Dependency injection for Persona Service."""

import logging
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials, APIKeyHeader

from eightton.config import settings
from eightton.entity.user import User
from eightton.repository.user_repository import UserRepository
from eightton.repository.review_record_repository import ReviewRecordRepository
from eightton.repository.persona_rule_repository import PersonaRuleRepository
from eightton.service.auth_service import AuthService
from eightton.service.persona_service import PersonaService
from eightton.util.database import get_database

security = HTTPBearer(auto_error=False)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


# ============================================================================
# Repository Dependencies
# ============================================================================

def get_user_repository() -> UserRepository:
    """Get UserRepository instance."""
    db = get_database()
    return UserRepository(db["users"])


def get_review_record_repository() -> ReviewRecordRepository:
    """Get ReviewRecordRepository instance."""
    db = get_database()
    return ReviewRecordRepository(db["review_records"])


def get_persona_rule_repository() -> PersonaRuleRepository:
    """Get PersonaRuleRepository instance."""
    db = get_database()
    return PersonaRuleRepository(db["persona_rules"])


# ============================================================================
# Service Dependencies
# ============================================================================

def get_auth_service(
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
) -> AuthService:
    """Get AuthService instance."""
    return AuthService(user_repo)


def get_persona_service(
    record_repo: Annotated[ReviewRecordRepository, Depends(get_review_record_repository)],
    rule_repo: Annotated[PersonaRuleRepository, Depends(get_persona_rule_repository)],
) -> PersonaService:
    """Get PersonaService instance."""
    return PersonaService(record_repo, rule_repo)


# ============================================================================
# Auth Dependencies
# ============================================================================

async def get_current_user_or_api_key(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    api_key: str | None = Depends(api_key_header),
    auth_service: AuthService = Depends(get_auth_service),
    user_repo: UserRepository = Depends(get_user_repository),
) -> User:
    """Get current user from JWT token OR validate API Key.

    For API Key auth, returns a system user or creates one if needed.
    This allows Custom GPT / MCP clients to access the API.
    """
    logger = logging.getLogger(__name__)

    logger.info(
        f"Auth attempt - API Key present: {bool(api_key)}, Bearer present: {bool(credentials)}"
    )
    if api_key:
        logger.info(f"API Key received (first 8 chars): {api_key[:8]}...")

    # Try API Key first
    if api_key:
        if not settings.api_key:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="API Key authentication not configured",
            )
        if api_key != settings.api_key:
            logger.warning(
                f"API Key mismatch. Expected starts with: {settings.api_key[:8]}, "
                f"got: {api_key[:8]}"
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API Key",
            )
        return await _get_or_create_system_user(user_repo)

    # Try JWT Bearer token
    if credentials:
        user = await auth_service.validate_token(credentials.credentials)
        if user:
            return user

    # No authentication provided (or failed) -> Default to system user
    return await _get_or_create_system_user(user_repo)


async def _get_or_create_system_user(user_repo: UserRepository) -> User:
    """Get or create the system user for API key auth."""
    system_user = await user_repo.find_by_github_id("api-key-user")
    if not system_user:
        from eightton.entity.user import UserRole

        system_user = User(
            github_id="api-key-user",
            github_username="api-key-user",
            github_token=settings.github_test_token,
            role=UserRole.LEADER,
        )
        system_user = await user_repo.insert(system_user)
    else:
        if system_user.github_token != settings.github_test_token:
            await user_repo.update(
                system_user.id, {"github_token": settings.github_test_token}
            )
            system_user.github_token = settings.github_test_token
    return system_user


# Type aliases for cleaner dependency injection
CurrentUserOrApiKey = Annotated[User, Depends(get_current_user_or_api_key)]
PersonaServiceDep = Annotated[PersonaService, Depends(get_persona_service)]
