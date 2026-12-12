"""Async SQLAlchemy engine, session dependency, and idempotent default seeding."""
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.app.config import settings
from backend.app.core.security import hash_password
from backend.app.db.models import (
    Base,
    ModelConfiguration,
    PermissionPolicy,
    User,
)


connect_args = (
    {"check_same_thread": False, "timeout": 30}
    if settings.database_url.startswith("sqlite")
    else {}
)
engine = create_async_engine(
    settings.database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
)
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


@asynccontextmanager
async def session_scope() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def seed_defaults(db: AsyncSession) -> None:
    # 1. Seed default demo user for local testing (non-hardcoded auth still enforced via JWT)
    res = await db.execute(select(User).where(User.email == "demo@zenith.ai"))
    if not res.scalar_one_or_none():
        db.add(
            User(
                id="usr_zenith_demo",
                email="demo@zenith.ai",
                full_name="Zenith Operator",
                hashed_password=hash_password("ZenithDemo2026!"),
                role="admin",
                is_active=True,
            )
        )

    res_legacy = await db.execute(select(User).where(User.email == "demo@nexus.ai"))
    if not res_legacy.scalar_one_or_none():
        db.add(
            User(
                id="usr_demo_operator",
                email="demo@nexus.ai",
                full_name="Zenith Legacy Operator",
                hashed_password=hash_password("NexusDemo2026!"),
                role="admin",
                is_active=True,
            )
        )

    # 2. Seed model provider configurations
    providers = [
        {
            "id": "mod_local",
            "provider": "local",
            "display_name": "ZENITH Deterministic Local Engine",
            "model_name": "zenith-deterministic-v1",
            "base_url": None,
            "is_active": settings.default_llm_provider == "local",
        },
        {
            "id": "mod_gemini",
            "provider": "gemini",
            "display_name": "Google Gemini API",
            "model_name": "gemini-2.5-flash",
            "base_url": "https://generativelanguage.googleapis.com",
            "is_active": settings.default_llm_provider == "gemini",
        },
        {
            "id": "mod_openai",
            "provider": "openai",
            "display_name": "OpenAI API",
            "model_name": "gpt-4o-mini",
            "base_url": "https://api.openai.com/v1",
            "is_active": settings.default_llm_provider == "openai",
        },
        {
            "id": "mod_groq",
            "provider": "groq",
            "display_name": "Groq Free/Cloud API",
            "model_name": "llama-3.3-70b-versatile",
            "base_url": "https://api.groq.com/openai/v1",
            "is_active": settings.default_llm_provider == "groq",
        },
        {
            "id": "mod_ollama",
            "provider": "ollama",
            "display_name": "Ollama (Local Models)",
            "model_name": "llama3.1",
            "base_url": settings.ollama_base_url,
            "is_active": settings.default_llm_provider == "ollama",
        },
    ]
    for p in providers:
        r = await db.execute(select(ModelConfiguration).where(ModelConfiguration.id == p["id"]))
        existing_mod = r.scalar_one_or_none()
        if not existing_mod:
            db.add(ModelConfiguration(**p))
        elif existing_mod.id == "mod_local":
            existing_mod.display_name = "ZENITH Deterministic Local Engine"
            existing_mod.model_name = "zenith-deterministic-v1"

    # 3. Seed 4 Security Permission Levels
    policies = [
        {
            "level": "READ",
            "auto_allow": True,
            "requires_approval": False,
            "description": "Read information from authorized local documents, memory, or read-only sources.",
        },
        {
            "level": "WRITE",
            "auto_allow": True,
            "requires_approval": False,
            "description": "Create or modify permitted application data inside approved workspace boundaries.",
        },
        {
            "level": "EXTERNAL_ACTION",
            "auto_allow": False,
            "requires_approval": True,
            "description": "Perform actions involving external services (sending email, creating GitHub issues, calendar events).",
        },
        {
            "level": "RESTRICTED",
            "auto_allow": False,
            "requires_approval": True,
            "description": "Sensitive, irreversible, or privileged actions requiring explicit user confirmation.",
        },
    ]
    for pol in policies:
        r = await db.execute(select(PermissionPolicy).where(PermissionPolicy.level == pol["level"]))
        if not r.scalar_one_or_none():
            db.add(PermissionPolicy(**pol))

    await db.commit()

    from backend.app.tools.registry import seed_tools
    await seed_tools(db)


async def _ensure_upgrade_columns(conn) -> None:
    """Ensures new columns exist on pre-existing local SQLite/Postgres databases safely."""
    migrations = [
        ("agent_tasks", "collaboration_trace", "TEXT DEFAULT '[]' NOT NULL"),
        ("memory_records", "scope", "VARCHAR(32) DEFAULT 'user' NOT NULL"),
        ("memory_records", "project_name", "VARCHAR(120)"),
        ("memory_records", "retention_days", "INTEGER"),
        ("memory_records", "expires_at", "DATETIME"),
        ("workflow_runs", "checkpoint_state", "TEXT DEFAULT '{}' NOT NULL"),
        ("workflow_runs", "paused_at", "DATETIME"),
    ]
    is_sqlite = settings.database_url.startswith("sqlite")
    if is_sqlite:
        for table, col, ddl in migrations:
            res = await conn.execute(text(f"PRAGMA table_info({table})"))
            cols = {row[1] for row in res.fetchall()}
            if cols and col not in cols:
                await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))
    else:
        for table, col, ddl in migrations:
            pg_ddl = ddl.replace("DATETIME", "TIMESTAMPTZ").replace("TEXT DEFAULT '[]'", "JSONB DEFAULT '[]'::jsonb").replace("TEXT DEFAULT '{}'", "JSONB DEFAULT '{}'::jsonb")
            await conn.execute(
                text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {pg_ddl}")
            )


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await _ensure_upgrade_columns(conn)
    async with AsyncSessionLocal() as db:
        await seed_defaults(db)
