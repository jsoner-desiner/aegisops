"""Application configuration using Pydantic Settings."""

from functools import lru_cache

from pydantic import Field, PostgresDsn, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="AegisOps", description="Application name")
    app_version: str = Field(default="0.1.0", description="Application version")
    debug: bool = Field(default=False, description="Debug mode")
    log_level: str = Field(default="INFO", description="Logging level")

    # Server
    host: str = Field(default="0.0.0.0", description="Server host")
    port: int = Field(default=8000, description="Server port")

    # Database
    database_url: PostgresDsn = Field(
        default="postgresql+asyncpg://aegisops:aegisops@localhost:5432/aegisops",
        description="PostgreSQL connection URL",
    )
    database_pool_size: int = Field(default=20, description="Database connection pool size")
    database_max_overflow: int = Field(default=10, description="Database max overflow")

    # Redis
    redis_url: RedisDsn = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL",
    )

    # Kafka
    kafka_bootstrap_servers: str = Field(
        default="localhost:9092",
        description="Kafka bootstrap servers",
    )

    # Security
    secret_key: str = Field(
        default="change-me-in-production",
        description="JWT secret key",
    )
    access_token_expire_minutes: int = Field(
        default=60,
        description="Access token expiration in minutes",
    )

    # LLM
    llm_provider: str = Field(default="deepseek", description="LLM provider")
    llm_api_key: str = Field(default="", description="LLM API key")
    llm_model: str = Field(default="deepseek-chat", description="LLM model name")
    llm_base_url: str = Field(default="", description="LLM base URL")
    llm_max_tokens: int = Field(default=4096, description="Max tokens per request")
    llm_temperature: float = Field(default=0.1, description="LLM temperature")

    # Observability
    otel_exporter_endpoint: str = Field(
        default="",
        description="OpenTelemetry exporter endpoint",
    )
    jaeger_endpoint: str = Field(
        default="",
        description="Jaeger collector endpoint",
    )

    # Operations
    max_auto_retry: int = Field(default=3, description="Max automatic retry count")
    diagnosis_timeout_seconds: int = Field(
        default=120,
        description="Diagnosis timeout in seconds",
    )
    decision_timeout_seconds: int = Field(
        default=30,
        description="Decision engine timeout in seconds",
    )


@lru_cache
def get_settings() -> Settings:
    """Get cached application settings."""
    return Settings()
