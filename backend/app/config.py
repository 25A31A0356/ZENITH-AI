"""Environment-driven configuration for ZENITH AI."""
from pathlib import Path
from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BACKEND_DIR / "storage"
UPLOADS_DIR = STORAGE_DIR / "uploads"
WORKSPACE_SANDBOX_DIR = BACKEND_DIR / "workspace_sandbox"

for _d in (UPLOADS_DIR, WORKSPACE_SANDBOX_DIR):
    _d.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ZENITH AI"
    app_tagline: str = "Understand. Plan. Execute. Verify."
    app_env: str = "development"
    app_version: str = "1.0.0"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,https://25a31a0356.github.io"

    # Security & JWT
    jwt_secret_key: str = "dev-local-nexus-secret-change-in-production-min-32-chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # Database
    database_url: str = f"sqlite+aiosqlite:///{(BACKEND_DIR / 'nexus_local.db').as_posix()}"
    redis_url: str = ""

    @field_validator("database_url")
    @classmethod
    def _normalize_relative_sqlite_path(cls, val: str) -> str:
        prefix = "sqlite+aiosqlite:///./"
        if val.startswith(prefix):
            rel = val[len(prefix) :].lstrip("/")
            return f"sqlite+aiosqlite:///{(ROOT_DIR / rel).as_posix()}"
        return val

    # AI Providers
    default_llm_provider: str = "local"
    default_llm_model: str = "zenith-deterministic-v1"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    groq_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"

    # External Integrations (remain disconnected unless configured)
    github_token: str = ""
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    google_calendar_client_id: str = ""
    google_calendar_client_secret: str = ""
    youtube_client_id: str = ""
    youtube_client_secret: str = ""
    mcp_server_urls: str = ""

    # Execution & Sandbox Guardrails
    max_upload_size_mb: int = 25
    max_step_retries: int = 2
    default_tool_timeout_sec: int = 15
    rate_limit_per_minute: int = 60

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def sync_database_url(self) -> str:
        return (
            self.database_url.replace("+aiosqlite", "")
            .replace("+asyncpg", "+psycopg2")
        )


settings = Settings()
