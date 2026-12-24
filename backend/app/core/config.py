from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "StackMind"
    APP_ENV: Literal["development", "test", "production"] = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"

    # Security & Auth
    SECRET_KEY: str = "dev-insecure-secret-key-change-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    ENCRYPTION_KEY: str = ""

    # Database
    DATABASE_URL: str = "postgresql+psycopg://stackmind:stackmind@localhost:5432/stackmind"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    USE_REDIS: bool = False

    # GitHub OAuth
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/github/callback"
    GITHUB_OAUTH_SCOPES: str = "read:user user:email public_repo"

    # LLM Provider
    LLM_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    LLM_TIMEOUT_SECONDS: int = 45
    RAG_MAX_CONTEXT_CHARS: int = 24000

    # Embeddings & Vector Store
    EMBEDDING_PROVIDER: str = "local"
    LOCAL_EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    EMBEDDING_MODEL_VERSION: str = "1.5"
    EMBEDDING_BATCH_SIZE: int = 32
    GEMINI_EMBEDDING_MODEL: str = "text-embedding-004"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    CHROMA_PERSIST_DIR: str = "./data/chroma"
    INDEX_STORAGE_DIR: str = "./data/indexes"
    RETRIEVAL_TOP_K: int = 10
    RETRIEVAL_RRF_K: int = 60
    RETRIEVAL_DEP_HOPS: int = 1

    # Storage & Limits
    STORAGE_REPOS_DIR: str = "./data/repos"
    MAX_REPO_SIZE_MB: int = 200
    MAX_FILE_SIZE_KB: int = 512
    INGESTION_TIMEOUT_SECONDS: int = 120

    # Sandbox
    SANDBOX_DOCKER_IMAGE: str = "stackmind-sandbox-python:latest"
    SANDBOX_TIMEOUT_SECONDS: int = 60
    SANDBOX_MEMORY_LIMIT: str = "512m"
    SANDBOX_CPU_LIMIT: float = 1.0
    SANDBOX_ENABLED: bool = True


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
