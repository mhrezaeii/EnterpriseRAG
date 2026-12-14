from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "EnterpriseRAG API"
    environment: str = "development"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+asyncpg://enterprise_rag:enterprise_rag@localhost:5432/enterprise_rag"\n    secret_key: str = "local-development-secret-change-before-deploy-32chars"\n    jwt_algorithm: str = "HS256"\n    access_token_expire_minutes: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
