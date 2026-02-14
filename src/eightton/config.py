"""Eightton Persona configuration."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "Eightton Persona"
    app_version: str = "0.1.0"
    debug: bool = False

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    # MongoDB
    mongodb_uri: str = Field(default="mongodb://localhost:27017")
    mongodb_database: str = Field(default="eightton")

    # GitHub OAuth
    github_client_id: str = Field(default="")
    github_client_secret: str = Field(default="")
    github_redirect_uri: str = Field(default="http://localhost:8000/auth/github/callback")

    # JWT
    jwt_secret_key: str = Field(default="your-secret-key-change-in-production")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7  # 7 days

    # OpenAI (for embedding, summarization, classification)
    openai_api_key: str = Field(default="")
    openai_model: str = Field(default="gpt-4o")

    # API Key Authentication (for Custom GPT / MCP clients)
    api_key: str = Field(default="")

    # GitHub Personal Access Token (for system user / testing)
    github_test_token: str = Field(default="")

    # Persona / Embedding
    openai_embedding_model: str = Field(default="text-embedding-3-small")
    persona_vector_provider: str = Field(default="in_memory")  # "in_memory" | "atlas"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
