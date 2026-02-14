"""Authentication service."""

from datetime import datetime, timedelta, timezone

from jose import jwt

from eightton.config import settings
from eightton.entity.user import User
from eightton.integration.github_client import GitHubClient
from eightton.repository.user_repository import UserRepository


class AuthService:
    """Authentication service for GitHub OAuth."""

    def __init__(self, user_repository: UserRepository):
        self._user_repository = user_repository

    async def authenticate_with_github(self, code: str) -> tuple[User, str]:
        """Authenticate user with GitHub OAuth code.
        
        Returns:
            Tuple of (user, jwt_token)
        """
        # Exchange code for token
        github_client = GitHubClient.__new__(GitHubClient)
        token_data = await github_client.exchange_code_for_token(
            code=code,
            client_id=settings.github_client_id,
            client_secret=settings.github_client_secret,
        )
        
        access_token = token_data.get("access_token")
        if not access_token:
            raise ValueError("Failed to get access token from GitHub")
        
        # Get user info from GitHub
        github = GitHubClient(access_token)
        user_info = github.get_user_info()
        github.close()
        
        # Find or create user
        user = await self._user_repository.find_by_github_id(user_info["id"])
        
        if user:
            # Update token
            user = await self._user_repository.update(
                user.id,
                {
                    "github_token": access_token,
                    "github_avatar_url": user_info.get("avatar_url"),
                    "updated_at": datetime.now(timezone.utc),
                },
            )
        else:
            # Create new user
            user = User(
                github_id=user_info["id"],
                github_username=user_info["login"],
                github_token=access_token,
                github_avatar_url=user_info.get("avatar_url"),
            )
            user = await self._user_repository.insert(user)
        
        # Generate JWT token
        jwt_token = self._create_jwt_token(user)
        
        return user, jwt_token

    async def get_user_by_id(self, user_id: str) -> User | None:
        """Get user by ID."""
        return await self._user_repository.find_by_id(user_id)

    async def validate_token(self, token: str) -> User | None:
        """Validate JWT token and return user."""
        try:
            payload = jwt.decode(
                token,
                settings.jwt_secret_key,
                algorithms=[settings.jwt_algorithm],
            )
            user_id = payload.get("sub")
            if not user_id:
                return None
            return await self._user_repository.find_by_id(user_id)
        except jwt.JWTError:
            return None

    def _create_jwt_token(self, user: User) -> str:
        """Create JWT token for user."""
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
        payload = {
            "sub": str(user.id),
            "github_username": user.github_username,
            "exp": expire,
        }
        return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
