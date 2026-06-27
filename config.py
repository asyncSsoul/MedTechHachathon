"""
Configuration management for MedPartners backend.
Supports environment-based config with sensible defaults.
"""

import logging
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # App
    APP_NAME: str = "MedPartners Backend"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False
    ENV: Literal["development", "staging", "production"] = "development"

    # Database
    DATABASE_URL: str = "postgresql://user:password@localhost:5432/medpartners"
    DATABASE_ECHO: bool = False  # Log SQL statements in debug mode
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_BROKER_URL: str = "redis://localhost:6379/1"

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"
    CELERY_TASK_TIME_LIMIT: int = 3600  # 1 hour
    CELERY_TASK_SOFT_TIME_LIMIT: int = 3300  # 55 minutes

    # File Storage
    STORAGE_TYPE: Literal["local", "s3"] = "local"  # local or s3
    LOCAL_STORAGE_PATH: str = "./media"
    S3_BUCKET_NAME: str = ""
    S3_REGION: str = "us-east-1"
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    MAX_UPLOAD_SIZE_MB: int = 500

    # NLP/Matching
    FUZZY_MATCH_THRESHOLD: float = 0.85
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"  # Lightweight model
    SEMANTIC_SIMILARITY_THRESHOLD: float = 0.75

    # Parsing
    OCR_ENABLED: bool = True
    OCR_WORKER_POOL_SIZE: int = 2

    # API
    API_PREFIX: str = "/api/v1"
    ALLOWED_ORIGINS: list = ["*"]

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"  # json or text

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Configure logging
def setup_logging(settings: Settings = None):
    """Configure application logging."""
    if settings is None:
        settings = get_settings()

    log_level = getattr(logging, settings.LOG_LEVEL)

    if settings.LOG_FORMAT == "json":
        from pythonjsonlogger import jsonlogger

        handler = logging.StreamHandler()
        formatter = jsonlogger.JsonFormatter()
        handler.setFormatter(formatter)
        logging.basicConfig(level=log_level, handlers=[handler])
    else:
        logging.basicConfig(
            level=log_level,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        )

    return logging.getLogger(__name__)