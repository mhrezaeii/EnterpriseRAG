from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


DEFAULT_DEVELOPMENT_SECRET = "local-development-secret-change-before-deploy-32chars"
DEFAULT_DEVELOPMENT_DATABASE_URL = (
    "postgresql+asyncpg://enterprise_rag:enterprise_rag@localhost:5432/enterprise_rag"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True)

    app_name: str = "EnterpriseRAG API"
    environment: str = "development"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    cors_allowed_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    metrics_enabled: bool = False
    metrics_token: str | None = None
    database_url: str = DEFAULT_DEVELOPMENT_DATABASE_URL
    secret_key: str = DEFAULT_DEVELOPMENT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    storage_path: str = "/data/documents"
    storage_backend: Literal["local", "s3"] = "local"
    storage_s3_bucket: str = ""
    storage_s3_endpoint_url: str | None = None
    storage_s3_region: str = "us-east-1"
    storage_s3_access_key: str | None = None
    storage_s3_secret_key: str | None = None
    max_upload_bytes: int = 10 * 1024 * 1024
    embedding_base_url: str | None = None
    embedding_model: str | None = None
    embedding_api_key: str | None = None
    embedding_dimensions: Literal[384] = 384
    embedding_timeout_seconds: float = 30.0
    generation_base_url: str | None = None
    generation_model: str | None = None
    generation_api_key: str | None = None
    generation_timeout_seconds: float = Field(default=60.0, ge=1, le=300)
    generation_max_output_tokens: int = Field(default=1200, ge=1, le=8192)
    reranker_base_url: str | None = None
    reranker_model: str | None = None
    reranker_api_key: str | None = None
    reranker_timeout_seconds: float = Field(default=30.0, ge=1, le=300)
    ingestion_poll_interval_seconds: float = 2.0
    ingestion_lease_seconds: int = 900
    ingestion_retry_base_seconds: int = 5
    ingestion_max_attempts: int = 5
    storage_deletion_retry_seconds: int = 30
    document_retention_days: int | None = Field(default=None, ge=1)
    storage_orphan_grace_hours: int = Field(default=24, ge=1)
    storage_orphan_cleanup_enabled: bool = False
    storage_maintenance_interval_seconds: int = Field(default=3600, ge=1)
    storage_maintenance_batch_size: int = Field(default=100, ge=1)

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        if self.metrics_enabled and (
            not self.metrics_token or len(self.metrics_token) < 32 or len(set(self.metrics_token)) < 12
        ):
            raise ValueError("METRICS_TOKEN must be at least 32 characters with sufficient random diversity")
        if self.environment.strip().lower() == "production":
            normalized_secret = self.secret_key.strip().lower()
            if normalized_secret == DEFAULT_DEVELOPMENT_SECRET or normalized_secret.startswith(
                ("replace-", "change-me", "your-")
            ):
                raise ValueError("SECRET_KEY must be replaced with a unique random value")
            if len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must contain at least 32 characters in production")
            if len(set(self.secret_key)) < 12:
                raise ValueError("SECRET_KEY must contain sufficient random character diversity")
            database = make_url(self.database_url)
            database_password = (database.password or "").strip().lower()
            if (
                database.username in {"enterprise_rag", "postgres"}
                and database_password in {"enterprise_rag", "postgres"}
            ) or (
                len(database_password) < 16
                or database_password.startswith(("replace-", "change-me", "your-"))
                or database_password == "url_encoded_password"
            ):
                raise ValueError("Production database credentials must be strong and must not be placeholders")
            if not self.cors_allowed_origins or any(
                not origin.startswith("https://") or "localhost" in origin or "127.0.0.1" in origin
                for origin in self.cors_allowed_origins
            ):
                raise ValueError("Production CORS origins must be explicit HTTPS origins")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
