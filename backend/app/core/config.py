"""Application settings and environment configuration."""

import os
from pathlib import Path
from typing import List, Optional, Union
from pydantic import computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_DEV_SECRET_KEY = "predictrx_super_secret_jwt_key_change_in_production_2026_xyz"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    PROJECT_NAME: str = "PredictRx-AI (PredictRx BD)"
    PROJECT_VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # Security & JWT
    SECRET_KEY: str = DEFAULT_DEV_SECRET_KEY
    ENFORCE_PROD_SECRETS: bool = True
    REQUIRE_AUTH_FOR_PHI: bool = False
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # Rate Limiting (per IP per minute) & Optional Redis Backing
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_AUTH_PER_MIN: int = 30
    RATE_LIMIT_AI_PER_MIN: int = 45
    TRUST_PROXY_HEADERS: bool = False
    REDIS_URL: Optional[str] = None
    REDIS_CACHE_TTL_SECONDS: int = 86400

    # CORS (no wildcard '*' with allow_credentials=True)
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://localhost:8000",
        "https://predict-rx-ai.vercel.app",
        "https://predict-rx-ai.up.railway.app",
    ]
    BACKEND_CORS_ORIGIN_REGEX: Optional[str] = r"^https://predict-rx-ai(-[a-z0-9-]+)?\.vercel\.app$"

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            v_str = v.strip()
            if v_str.startswith("[") and v_str.endswith("]"):
                import json
                try:
                    parsed = json.loads(v_str)
                    if isinstance(parsed, list):
                        return [str(i).strip() for i in parsed if str(i).strip()]
                except Exception:
                    pass
            return [i.strip().strip('"').strip("'") for i in v_str.strip("[]").split(",") if i.strip().strip('"').strip("'")]
        elif isinstance(v, list):
            return [str(i).strip() for i in v if str(i).strip()]
        raise ValueError(v)

    # Isolated PredictRx PostgreSQL Database (Host Port 5434)
    DATABASE_URL: Optional[str] = None
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5434
    POSTGRES_USER: str = "predictrx_user"
    POSTGRES_PASSWORD: str = "predictrx_password_dev"
    POSTGRES_DB: str = "predictrx_db"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        if self.DATABASE_URL:
            url = self.DATABASE_URL.strip().strip('"').strip("'")
            if url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+psycopg://", 1)
            elif url.startswith("postgresql://") and not url.startswith("postgresql+psycopg://"):
                url = url.replace("postgresql://", "postgresql+psycopg://", 1)
            return url
        return (
            f"postgresql+psycopg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@"
            f"{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # File Upload Directory
    UPLOAD_DIR: Path = Path("uploads")
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB
    ALLOWED_EXTENSIONS: set[str] = {"jpg", "jpeg", "png", "webp", "pdf"}
    ALLOWED_MIME_TYPES: set[str] = {
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf",
    }

    # Vision LLM & AI Engine Configuration
    LLM_PROVIDER: str = "gemini"
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_FALLBACK_MODEL: str = "gemini-2.5-pro"
    VISION_TIER_TIMEOUT_SECONDS: float = 25.0
    GITHUB_MODELS_TOKEN: Optional[str] = None
    GITHUB_MODELS_MODEL: str = "gpt-4o"
    GITHUB_MODELS_FALLBACK_MODEL: str = "openai/gpt-4o-mini"
    GITHUB_MODELS_ENDPOINT: str = "https://models.inference.ai.azure.com/chat/completions"
    ANTHROPIC_API_KEY: Optional[str] = None
    ANTHROPIC_MODEL: str = "claude-sonnet-4-5"

    # NIH RxNorm REST API Fallback (Global Generic Normalization)
    RXNORM_FALLBACK_ENABLED: bool = True
    RXNORM_TIMEOUT_SECONDS: float = 2.5
    RXNORM_CACHE_MAXSIZE: int = 1024


settings = Settings()
