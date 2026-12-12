"""System health, model configurations, and execution logs endpoints."""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.auth import get_current_user
from backend.app.config import settings
from backend.app.core.security import mask_secret, obfuscate_secret, redact_secrets
from backend.app.db.models import (
    AgentTask,
    ExecutionLog,
    ModelConfiguration,
    ToolConnection,
    UploadedDocument,
    User,
    utcnow,
)
from backend.app.db.session import get_db
from backend.app.schemas.api import ModelConfigUpdateRequest


router = APIRouter(tags=["System & Models"])


@router.get("/api/system/health")
async def system_health(db: AsyncSession = Depends(get_db)):
    db_ok = True
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    active_model_res = await db.execute(
        select(ModelConfiguration).where(ModelConfiguration.is_active.is_(True))
    )
    active_model = active_model_res.scalar_one_or_none()

    task_count = (await db.execute(select(func.count(AgentTask.id)))).scalar() or 0
    doc_count = (await db.execute(select(func.count(UploadedDocument.id)))).scalar() or 0
    conn_res = await db.execute(select(ToolConnection))
    connections = conn_res.scalars().all()

    return {
        "status": "healthy" if db_ok else "degraded",
        "app_name": settings.app_name,
        "tagline": settings.app_tagline,
        "version": settings.app_version,
        "environment": settings.app_env,
        "database": {
            "connected": db_ok,
            "dialect": "postgresql" if "postgresql" in settings.database_url else "sqlite",
        },
        "active_model": {
            "provider": active_model.provider if active_model else settings.default_llm_provider,
            "model_name": active_model.model_name if active_model else settings.default_llm_model,
            "has_api_key": bool(active_model and active_model.api_key_encrypted),
        },
        "metrics": {
            "total_tasks": task_count,
            "uploaded_documents": doc_count,
            "connected_tools": sum(1 for c in connections if c.status == "connected"),
            "simulated_tools": sum(1 for c in connections if c.status == "simulated"),
        },
    }


@router.get("/api/models")
async def list_models(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ModelConfiguration).order_by(ModelConfiguration.id.asc()))
    models = res.scalars().all()
    return {
        "models": [
            {
                "id": m.id,
                "provider": m.provider,
                "display_name": m.display_name,
                "model_name": m.model_name,
                "base_url": m.base_url,
                "supports_tool_calling": m.supports_tool_calling,
                "supports_structured_output": m.supports_structured_output,
                "is_active": m.is_active,
                "temperature": m.temperature,
                "max_tokens": m.max_tokens,
                "has_api_key": bool(m.api_key_encrypted),
                "masked_api_key": mask_secret(m.api_key_encrypted),
            }
            for m in models
        ]
    }


@router.put("/api/models")
async def update_model_config(
    req: ModelConfigUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ModelConfiguration).where(ModelConfiguration.provider == req.provider)
    )
    cfg = res.scalar_one_or_none()
    if not cfg:
        raise HTTPException(status_code=404, detail=f"Unknown provider '{req.provider}'")

    cfg.model_name = req.model_name
    cfg.base_url = req.base_url
    cfg.temperature = req.temperature
    cfg.max_tokens = req.max_tokens
    cfg.updated_at = utcnow()
    if req.api_key is not None and req.api_key.strip():
        clean_key = req.api_key.strip()
        if req.provider == "gemini" and clean_key.startswith("sk-"):
            raise HTTPException(
                status_code=400,
                detail="The supplied key starts with 'sk-' (OpenAI format) rather than a Google Gemini key.",
            )
        if req.provider == "openai" and clean_key.startswith(("AIza", "gsk_")):
            raise HTTPException(
                status_code=400,
                detail="The supplied key format does not match OpenAI API keys.",
            )
        if req.provider == "groq" and not clean_key.startswith("gsk_"):
            raise HTTPException(
                status_code=400,
                detail="Groq API keys normally start with 'gsk_'. Check provider selection.",
            )
        cfg.api_key_encrypted = obfuscate_secret(clean_key)
        if req.provider == "gemini":
            gf_res = await db.execute(
                select(ToolConnection).where(ToolConnection.tool_id == "google_flow")
            )
            gf_conn = gf_res.scalar_one_or_none()
            if gf_conn and gf_conn.status == "disconnected":
                gf_conn.status = "connected"
                gf_conn.last_error = None
                gf_conn.last_checked_at = utcnow()

    if req.activate:
        all_res = await db.execute(select(ModelConfiguration))
        for item in all_res.scalars().all():
            item.is_active = item.provider == req.provider

    await db.commit()
    return {
        "status": "updated",
        "provider": cfg.provider,
        "model_name": cfg.model_name,
        "is_active": cfg.is_active,
    }


@router.post("/api/models/test")
async def test_model_provider(
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from backend.app.ai.provider import llm_gateway

    provider = payload.get("provider", "local")
    cfg = await llm_gateway.resolve_config(
        db,
        provider_override=provider,
        model_override=payload.get("model_name"),
    )
    if payload.get("api_key"):
        cfg["api_key"] = str(payload["api_key"]).strip()
    if payload.get("base_url"):
        cfg["base_url"] = str(payload["base_url"]).strip()

    if provider == "local":
        return {
            "ok": True,
            "provider": "local",
            "model_used": cfg["model_name"],
            "live_api": False,
            "message": "ZENITH Deterministic Local Engine is ready.",
        }

    if provider in {"gemini", "openai", "groq"} and not cfg.get("api_key"):
        return {
            "ok": False,
            "provider": provider,
            "model_used": cfg["model_name"],
            "live_api": False,
            "message": f"No API key configured for {provider}.",
        }

    res = await llm_gateway.complete(
        system_prompt="Reply with exactly OK.",
        user_prompt="Health check",
        config=cfg,
        fallback_fn=lambda: "FALLBACK",
    )
    return {
        "ok": bool(res["live_api"]),
        "provider": res["provider_used"],
        "model_used": res["model_used"],
        "live_api": bool(res["live_api"]),
        "message": (
            f"Connected to {provider} ({res['model_used']})."
            if res["live_api"]
            else f"Connection failed: {redact_secrets(str(res.get('error', 'Check credentials or endpoint.')))}"
        ),
    }


@router.get("/api/executions")
async def list_execution_logs(
    task_id: Optional[str] = None,
    agent_name: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=100, le=300),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = (
        select(ExecutionLog)
        .where((ExecutionLog.user_id == current_user.id) | (ExecutionLog.user_id.is_(None)))
        .order_by(desc(ExecutionLog.timestamp))
        .limit(limit)
    )
    if task_id:
        q = q.where(ExecutionLog.task_id == task_id)
    if agent_name:
        q = q.where(ExecutionLog.agent_name == agent_name)
    if status_filter:
        q = q.where(ExecutionLog.status == status_filter)

    res = await db.execute(q)
    logs = res.scalars().all()
    return {
        "logs": [
            {
                "id": log.id,
                "task_id": log.task_id,
                "stage": log.stage,
                "agent_name": log.agent_name,
                "tool_id": log.tool_id,
                "permission_level": log.permission_level,
                "status": log.status,
                "message": log.message,
                "details": log.details,
                "timestamp": log.timestamp.isoformat() if log.timestamp else None,
            }
            for log in logs
        ]
    }
