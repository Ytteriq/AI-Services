"""
app/config.py – Application configuration using Pydantic Settings.
All settings are loaded from environment variables or a .env file.
Never hardcode real credentials here.
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from typing import List, Optional

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ------------------------------------------------------------------ #
    # Application
    # ------------------------------------------------------------------ #
    APP_NAME: str = "Business Chatbot Backend"
    APP_ENV: str = "development"

    # ------------------------------------------------------------------ #
    # Database
    # ------------------------------------------------------------------ #
    DATABASE_URL: str  # required – must be set in environment

    # ------------------------------------------------------------------ #
    # JWT & Cookie Authentication
    # ------------------------------------------------------------------ #
    SECRET_KEY: str  # required
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    ACCESS_COOKIE_NAME: str = "nexusrag_access_token"
    REFRESH_COOKIE_NAME: str = "nexusrag_refresh_token"
    CSRF_COOKIE_NAME: str = "nexusrag_csrf_token"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"
    CSRF_PROTECTION_ENABLED: bool = True

    AUTH_COOKIE_DOMAIN: Optional[str] = None
    AUTH_COOKIE_SAMESITE: str = "lax"
    AUTH_COOKIE_SECURE: Optional[bool] = None
    ACCESS_COOKIE_PATH: str = "/"
    REFRESH_COOKIE_PATH: str = "/api/v1/auth"
    SESSION_RETENTION_DAYS: int = 30

    # ------------------------------------------------------------------ #
    # Storage
    # ------------------------------------------------------------------ #
    STORAGE_ROOT: str = "./storage/tenants"

    # ------------------------------------------------------------------ #
    # Cloudflare R2 Storage
    # ------------------------------------------------------------------ #
    R2_ENABLED: bool = False
    R2_ACCOUNT_ID: Optional[str] = None
    R2_ACCESS_KEY_ID: Optional[str] = None
    R2_SECRET_ACCESS_KEY: Optional[str] = None
    R2_BUCKET_NAME: str = "business-chatbot-storage"
    R2_ENDPOINT_URL: Optional[str] = None
    R2_REGION: str = "auto"

    # ------------------------------------------------------------------ #
    # Vector Database (Qdrant Cloud)
    # ------------------------------------------------------------------ #
    QDRANT_URL: Optional[str] = None
    QDRANT_API_KEY: Optional[str] = None
    QDRANT_COLLECTION_NAME: str = "Project_1"

    # ------------------------------------------------------------------ #
    # Embeddings & Chunking
    # ------------------------------------------------------------------ #
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION: int = 384
    EMBEDDING_BATCH_SIZE: int = 32
    QDRANT_UPSERT_BATCH_SIZE: int = 100
    CHUNK_SIZE: int = 800
    CHUNK_OVERLAP: int = 120

    # ------------------------------------------------------------------ #
    # Hybrid Retrieval & RAG Pipeline
    # ------------------------------------------------------------------ #
    RETRIEVAL_DENSE_TOP_K: int = 15
    RETRIEVAL_SPARSE_TOP_K: int = 15
    HYBRID_TOP_K: int = 10
    RRF_K: int = 60
    RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    RERANKER_TOP_K: int = 10
    RERANKER_ENABLED: bool = True
    # ------------------------------------------------------------------ #
    # Context Processing Layer & Flags
    # ------------------------------------------------------------------ #
    CONTEXT_RELEVANCE_FILTER_ENABLED: bool = False
    CONTEXT_SCORE_DELTA_FILTER_ENABLED: bool = False
    CONTEXT_SEMANTIC_DEDUP_ENABLED: bool = False
    CONTEXT_MMR_ENABLED: bool = False
    CONTEXT_EXACT_DEDUP_ENABLED: bool = True

    RAG_CONTEXT_TOKEN_BUDGET: int = 2048
    RAG_MAX_QUESTION_LENGTH: int = 4000
    CONTEXT_RELEVANCE_MIN_SCORE: float = -9.5
    CONTEXT_SCORE_DELTA_LIMIT: float = 7.5
    CONTEXT_SIMILARITY_THRESHOLD: float = 0.65
    CONTEXT_MAX_CHUNKS: int = 6
    CONTEXT_DIVERSITY_LAMBDA: float = 0.70

    # ------------------------------------------------------------------ #
    # LLM Provider (Groq)
    # ------------------------------------------------------------------ #
    LLM_PROVIDER: str = "groq"
    LLM_MODEL: str = "openai/gpt-oss-120b"
    LLM_API_KEY: Optional[str] = None

    # ------------------------------------------------------------------ #
    # Upload limits
    # ------------------------------------------------------------------ #
    MAX_UPLOAD_SIZE_MB: int = 20

    # ------------------------------------------------------------------ #
    # Monthly Message Usage Quota & Subscription Tiers
    # ------------------------------------------------------------------ #
    DEFAULT_MONTHLY_MESSAGE_LIMIT: int = 10000
    USAGE_WARNING_THRESHOLD_80: int = 80
    USAGE_WARNING_THRESHOLD_90: int = 90
    USAGE_WARNING_THRESHOLD_100: int = 100
    PLAN_MONTHLY_LIMITS: dict[str, Optional[int]] = {
        "free": 1000,
        "starter": 10000,
        "business": 50000,
        "enterprise": None,  # Custom limit per tenant (falls back to DEFAULT_MONTHLY_MESSAGE_LIMIT if unset)
    }

    # ------------------------------------------------------------------ #
    # Crawling limits (default and hard maximum bounds)
    # ------------------------------------------------------------------ #
    MAX_WEBSITE_PAGES: int = 7
    MAX_CRAWL_DEPTH: int = 2
    PAGE_TIMEOUT_SECONDS: int = 30
    MAX_CRAWL_DURATION_SECONDS: int = 900
    MAX_CONCURRENT_CRAWLS: int = 2
    MAX_PAGE_RESPONSE_SIZE_MB: int = 5
    MAX_TOTAL_CRAWL_SIZE_MB: int = 200

    # ------------------------------------------------------------------ #
    # Job queue
    # ------------------------------------------------------------------ #
    JOB_MAX_ATTEMPTS: int = 3
    JOB_RETRY_BASE_SECONDS: int = 5
    JOB_LEASE_SECONDS: int = 300       # seconds before an in-flight job is considered abandoned
    WORKER_POLL_INTERVAL_SECONDS: int = 5

    # ------------------------------------------------------------------ #
    # CORS
    # ------------------------------------------------------------------ #
    ALLOWED_CORS_ORIGINS: List[str] = ["http://localhost:3000"]

    # ------------------------------------------------------------------ #
    # Derived / computed
    # ------------------------------------------------------------------ #
    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def max_page_response_size_bytes(self) -> int:
        return self.MAX_PAGE_RESPONSE_SIZE_MB * 1024 * 1024

    @property
    def max_total_crawl_size_bytes(self) -> int:
        return self.MAX_TOTAL_CRAWL_SIZE_MB * 1024 * 1024

    # ------------------------------------------------------------------ #
    # Validators
    # ------------------------------------------------------------------ #
    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        if not v or v.strip() in ("", "postgresql+psycopg://USER:PASSWORD@HOST/DBNAME?sslmode=require"):
            raise ValueError(
                "DATABASE_URL must be set to a real Neon PostgreSQL connection string. "
                "See .env.example for the required format."
            )
        # Normalize standard PostgreSQL schemes to psycopg3 scheme
        if v.startswith("postgres://"):
            v = "postgresql+psycopg://" + v[len("postgres://"):]
        elif v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://"):]

        if not v.startswith(("postgresql+psycopg://", "postgresql+psycopg2://")):
            raise ValueError(
                "DATABASE_URL must start with 'postgresql+psycopg://' for psycopg3 compatibility."
            )
        return v

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, v: str) -> str:
        if not v or len(v) < 32:
            raise ValueError(
                "SECRET_KEY must be at least 32 characters. "
                "Generate one with: python -c \"import secrets; print(secrets.token_hex(32))\""
            )
        return v

    @field_validator("APP_ENV")
    @classmethod
    def validate_app_env(cls, v: str) -> str:
        allowed = {"development", "staging", "production"}
        if v not in allowed:
            raise ValueError(f"APP_ENV must be one of {allowed}, got '{v}'")
        return v

    @field_validator("AUTH_COOKIE_SAMESITE")
    @classmethod
    def validate_cookie_samesite(cls, v: str) -> str:
        normalized = v.strip().lower()
        allowed = {"lax", "strict", "none"}
        if normalized not in allowed:
            raise ValueError(
                f"AUTH_COOKIE_SAMESITE must be one of {allowed}, got '{v}'"
            )
        return normalized

    @field_validator("ALLOWED_CORS_ORIGINS")
    @classmethod
    def validate_cors_origins(cls, v: List[str]) -> List[str]:
        cleaned = [origin.strip().rstrip("/") for origin in v if origin and origin.strip()]
        if "*" in cleaned:
            raise ValueError(
                "Wildcard '*' is forbidden in ALLOWED_CORS_ORIGINS when credentialed cookies are enabled"
            )
        return cleaned

    @property
    def cookie_secure(self) -> bool:
        """Use Secure cookies in staging/production unless explicitly overridden."""
        if self.AUTH_COOKIE_SECURE is not None:
            return self.AUTH_COOKIE_SECURE
        return self.APP_ENV in {"staging", "production"}

    @property
    def r2_effective_endpoint_url(self) -> Optional[str]:
        if self.R2_ENDPOINT_URL:
            return self.R2_ENDPOINT_URL
        if self.R2_ACCOUNT_ID:
            return f"https://{self.R2_ACCOUNT_ID}.r2.cloudflarestorage.com"
        return None

    @model_validator(mode="after")
    def validate_crawl_limits(self) -> "Settings":
        if self.MAX_WEBSITE_PAGES < 1:
            raise ValueError("MAX_WEBSITE_PAGES must be at least 1")
        if self.MAX_CRAWL_DEPTH < 1:
            raise ValueError("MAX_CRAWL_DEPTH must be at least 1")
        # Hard upper bounds: enforce maximum 7 pages and crawl depth 2
        self.MAX_WEBSITE_PAGES = min(self.MAX_WEBSITE_PAGES, 7)
        self.MAX_CRAWL_DEPTH = min(self.MAX_CRAWL_DEPTH, 2)
        if self.MAX_CONCURRENT_CRAWLS < 1:
            raise ValueError("MAX_CONCURRENT_CRAWLS must be at least 1")
        if self.DEFAULT_MONTHLY_MESSAGE_LIMIT < 1:
            raise ValueError("DEFAULT_MONTHLY_MESSAGE_LIMIT must be at least 1")
        return self

    @model_validator(mode="after")
    def validate_r2_config(self) -> "Settings":
        if self.R2_ENABLED:
            missing = []
            if not self.R2_ACCESS_KEY_ID:
                missing.append("R2_ACCESS_KEY_ID")
            if not self.R2_SECRET_ACCESS_KEY:
                missing.append("R2_SECRET_ACCESS_KEY")
            if not self.R2_BUCKET_NAME:
                missing.append("R2_BUCKET_NAME")
            if not self.r2_effective_endpoint_url:
                missing.append("R2_ENDPOINT_URL or R2_ACCOUNT_ID")
            if missing:
                raise ValueError(
                    f"Cloudflare R2 is enabled (R2_ENABLED=true), but required configuration is missing: {', '.join(missing)}"
                )
        return self

    @property
    def is_qdrant_configured(self) -> bool:
        url = self.QDRANT_URL
        key = self.QDRANT_API_KEY
        if not url or not key:
            return False
        if "Mock" in type(url).__name__ or "Mock" in type(key).__name__:
            return False
        return True

    @model_validator(mode="after")
    def validate_chunking_and_embedding_config(self) -> "Settings":
        if self.CHUNK_SIZE < 50:
            raise ValueError("CHUNK_SIZE must be at least 50 characters")
        if self.CHUNK_OVERLAP < 0:
            raise ValueError("CHUNK_OVERLAP cannot be negative")
        if self.CHUNK_OVERLAP >= self.CHUNK_SIZE:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
        if self.EMBEDDING_BATCH_SIZE < 1:
            raise ValueError("EMBEDDING_BATCH_SIZE must be at least 1")
        if self.QDRANT_UPSERT_BATCH_SIZE < 1:
            raise ValueError("QDRANT_UPSERT_BATCH_SIZE must be at least 1")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached singleton Settings instance."""
    settings = Settings()  # type: ignore[call-arg]
    # Log non-sensitive config summary (credentials are strictly excluded)
    logger.info(
        "Settings loaded",
        extra={
            "app_name": settings.APP_NAME,
            "app_env": settings.APP_ENV,
            "storage_root": settings.STORAGE_ROOT,
            "max_upload_mb": settings.MAX_UPLOAD_SIZE_MB,
            "max_pages": settings.MAX_WEBSITE_PAGES,
            "r2_enabled": settings.R2_ENABLED,
            "r2_bucket": settings.R2_BUCKET_NAME,
        },
    )
    return settings
