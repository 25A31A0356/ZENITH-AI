"""Visual Workflow CRUD, AI graph generation, validation, execution, and webhook endpoints."""
import asyncio
import secrets
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.ai.provider import llm_gateway
from backend.app.api.auth import get_current_user
from backend.app.core.rate_limit import rate_limiter
from backend.app.db.models import User, Workflow, WorkflowRun, compute_duration_ms, gen_id, utcnow
from backend.app.db.session import AsyncSessionLocal, get_db
from backend.app.orchestrator.engine import orchestrator
from backend.app.schemas.api import (
    WorkflowApprovalRequest,
    WorkflowCreateRequest,
    WorkflowGenerateRequest,
    WorkflowRunRequest,
    WorkflowUpdateRequest,
)
from backend.app.workflows.ai_generator import (
    STARTER_WORKFLOW_TEMPLATES,
    generate_workflow_from_prompt,
)
from backend.app.workflows.executor import workflow_executor
from backend.app.workflows.validator import NODE_PALETTE, validate_workflow_graph


router = APIRouter(prefix="/api/workflows", tags=["Visual Workflows"])


def _serialize_workflow(wf: Workflow, validation: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    out = {
        "id": wf.id,
        "name": wf.name,
        "description": wf.description,
        "trigger_type": wf.trigger_type,
        "schedule_cron": wf.schedule_cron,
        "schedule_interval_minutes": wf.schedule_interval_minutes,
        "has_webhook_token": bool(wf.webhook_token),
        "is_active": wf.is_active,
        "is_template": wf.is_template,
        "nodes": wf.nodes or [],
        "edges": wf.edges or [],
        "ai_rationale": wf.ai_rationale,
        "created_by_mode": wf.created_by_mode,
        "last_run_at": wf.last_run_at.isoformat() if wf.last_run_at else None,
        "created_at": wf.created_at.isoformat() if wf.created_at else None,
        "updated_at": wf.updated_at.isoformat() if wf.updated_at else None,
    }
    if validation is not None:
        out["validation"] = validation
    return out


def _serialize_run(run: WorkflowRun) -> Dict[str, Any]:
    return {
        "id": run.id,
        "workflow_id": run.workflow_id,
        "trigger_source": run.trigger_source,
        "status": run.status,
        "current_node_id": run.current_node_id,
        "node_results": run.node_results or {},
        "execution_logs": run.execution_logs or [],
        "pending_approval": run.pending_approval or {},
        "final_output": run.final_output,
        "error_message": run.error_message,
        "duration_ms": compute_duration_ms(run.started_at, run.completed_at),
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "paused_at": run.paused_at.isoformat() if getattr(run, "paused_at", None) else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }


@router.get("/catalog")
async def get_workflow_catalog(current_user: User = Depends(get_current_user)):
    return {
        "node_palette": NODE_PALETTE,
        "templates": STARTER_WORKFLOW_TEMPLATES,
    }


@router.get("")
async def list_workflows(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Workflow)
        .where(Workflow.user_id == current_user.id)
        .order_by(desc(Workflow.updated_at))
    )
    items = list(res.scalars().all())
    return {"workflows": [_serialize_workflow(w) for w in items]}


@router.post("/generate")
async def generate_workflow_endpoint(
    req: WorkflowGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rate_limiter.check(f"wf_gen:{current_user.id}")
    llm_cfg = await llm_gateway.resolve_config(db)
    tools_map = await orchestrator._load_tools_map(db)
    generated = await generate_workflow_from_prompt(
        prompt=req.prompt, llm_config=llm_cfg, tools_map=tools_map
    )
    if req.name:
        generated["name"] = req.name.strip()

    if req.save_workflow:
        wf = Workflow(
            id=gen_id("wf"),
            user_id=current_user.id,
            name=generated["name"],
            description=generated["description"],
            trigger_type=generated["trigger_type"],
            schedule_cron=generated.get("schedule_cron"),
            schedule_interval_minutes=generated.get("schedule_interval_minutes"),
            webhook_token=secrets.token_urlsafe(24) if generated["trigger_type"] == "webhook" else None,
            is_active=True,
            nodes=generated["nodes"],
            edges=generated["edges"],
            ai_rationale=generated["ai_rationale"],
            created_by_mode="ai",
        )
        db.add(wf)
        await db.commit()
        await db.refresh(wf)
        generated["saved_workflow"] = _serialize_workflow(wf, generated["validation"])

    return generated


@router.post("", status_code=201)
async def create_workflow(
    req: WorkflowCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    nodes = [n.model_dump() for n in req.nodes]
    edges = [e.model_dump() for e in req.edges]
    tools_map = await orchestrator._load_tools_map(db)
    validation = validate_workflow_graph(nodes, edges, tools_map)
    if not validation["valid"]:
        raise HTTPException(status_code=400, detail="; ".join(validation["errors"]))

    wf = Workflow(
        id=gen_id("wf"),
        user_id=current_user.id,
        name=req.name.strip(),
        description=req.description.strip(),
        trigger_type=req.trigger_type,
        schedule_cron=req.schedule_cron,
        schedule_interval_minutes=req.schedule_interval_minutes,
        webhook_token=secrets.token_urlsafe(24) if req.trigger_type == "webhook" else None,
        is_active=req.is_active,
        nodes=nodes,
        edges=edges,
        ai_rationale=req.ai_rationale,
        created_by_mode=req.created_by_mode,
    )
    db.add(wf)
    await db.commit()
    await db.refresh(wf)
    return _serialize_workflow(wf, validation)


@router.get("/{workflow_id}")
async def get_workflow(
    workflow_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.user_id == current_user.id)
    )
    wf = res.scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    tools_map = await orchestrator._load_tools_map(db)
    validation = validate_workflow_graph(wf.nodes or [], wf.edges or [], tools_map)
    runs_res = await db.execute(
        select(WorkflowRun)
        .where(WorkflowRun.workflow_id == wf.id, WorkflowRun.user_id == current_user.id)
        .order_by(desc(WorkflowRun.created_at))
        .limit(15)
    )
    return {
        **_serialize_workflow(wf, validation),
        "runs": [_serialize_run(r) for r in runs_res.scalars().all()],
    }


@router.put("/{workflow_id}")
async def update_workflow(
    workflow_id: str,
    req: WorkflowUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.user_id == current_user.id)
    )
    wf = res.scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")

    nodes = [n.model_dump() for n in req.nodes] if req.nodes is not None else (wf.nodes or [])
    edges = [e.model_dump() for e in req.edges] if req.edges is not None else (wf.edges or [])
    tools_map = await orchestrator._load_tools_map(db)
    validation = validate_workflow_graph(nodes, edges, tools_map)
    if not validation["valid"]:
        raise HTTPException(status_code=400, detail="; ".join(validation["errors"]))

    if req.name is not None:
        wf.name = req.name.strip()
    if req.description is not None:
        wf.description = req.description.strip()
    if req.trigger_type is not None:
        wf.trigger_type = req.trigger_type
        if req.trigger_type == "webhook" and not wf.webhook_token:
            wf.webhook_token = secrets.token_urlsafe(24)
    if req.schedule_cron is not None:
        wf.schedule_cron = req.schedule_cron
    if req.schedule_interval_minutes is not None:
        wf.schedule_interval_minutes = req.schedule_interval_minutes
    if req.is_active is not None:
        wf.is_active = req.is_active
    if req.ai_rationale is not None:
        wf.ai_rationale = req.ai_rationale
    wf.nodes = nodes
    wf.edges = edges
    wf.updated_at = utcnow()
    await db.commit()
    await db.refresh(wf)
    return _serialize_workflow(wf, validation)


@router.delete("/{workflow_id}")
async def delete_workflow(
    workflow_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.user_id == current_user.id)
    )
    wf = res.scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    await db.delete(wf)
    await db.commit()
    return {"deleted": True, "id": workflow_id}


@router.post("/{workflow_id}/duplicate", status_code=201)
async def duplicate_workflow(
    workflow_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.user_id == current_user.id)
    )
    src = res.scalar_one_or_none()
    if not src:
        raise HTTPException(status_code=404, detail="Workflow not found")
    copy_wf = Workflow(
        id=gen_id("wf"),
        user_id=current_user.id,
        name=f"{src.name} (Copy)"[:200],
        description=src.description,
        trigger_type=src.trigger_type,
        schedule_cron=src.schedule_cron,
        schedule_interval_minutes=src.schedule_interval_minutes,
        webhook_token=secrets.token_urlsafe(24) if src.trigger_type == "webhook" else None,
        is_active=src.is_active,
        nodes=list(src.nodes or []),
        edges=list(src.edges or []),
        ai_rationale=src.ai_rationale,
        created_by_mode=src.created_by_mode,
    )
    db.add(copy_wf)
    await db.commit()
    await db.refresh(copy_wf)
    return _serialize_workflow(copy_wf)


@router.post("/{workflow_id}/validate")
async def validate_workflow_endpoint(
    workflow_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.user_id == current_user.id)
    )
    wf = res.scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    tools_map = await orchestrator._load_tools_map(db)
    return validate_workflow_graph(wf.nodes or [], wf.edges or [], tools_map)


@router.post("/{workflow_id}/run")
async def run_workflow_endpoint(
    workflow_id: str,
    req: WorkflowRunRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rate_limiter.check(f"wf_run:{current_user.id}")
    res = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.user_id == current_user.id)
    )
    wf = res.scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")

    tools_map = await orchestrator._load_tools_map(db)

    if req.background:
        run = WorkflowRun(
            id=gen_id("wfrun"),
            workflow_id=wf.id,
            user_id=current_user.id,
            trigger_source="manual",
            status="PENDING",
            node_results={},
            execution_logs=[],
            pending_approval={},
            started_at=utcnow(),
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)

        async def _bg(wf_id: str, run_id: str, uid: str, init_in: Dict[str, Any]):
            async with AsyncSessionLocal() as bg_db:
                w_r = await bg_db.execute(select(Workflow).where(Workflow.id == wf_id))
                r_r = await bg_db.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
                bg_wf = w_r.scalar_one_or_none()
                bg_run = r_r.scalar_one_or_none()
                if bg_wf and bg_run:
                    tm = await orchestrator._load_tools_map(bg_db)
                    await workflow_executor.execute_workflow(
                        bg_db,
                        workflow=bg_wf,
                        user_id=uid,
                        trigger_source="manual",
                        initial_input=init_in,
                        existing_run=bg_run,
                        tools_map=tm,
                    )

        asyncio.create_task(_bg(wf.id, run.id, current_user.id, req.initial_input))
        return _serialize_run(run)

    run = await workflow_executor.execute_workflow(
        db,
        workflow=wf,
        user_id=current_user.id,
        trigger_source="manual",
        initial_input=req.initial_input,
        tools_map=tools_map,
    )
    return _serialize_run(run)


@router.get("/{workflow_id}/runs")
async def list_workflow_runs(
    workflow_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(WorkflowRun)
        .where(WorkflowRun.workflow_id == workflow_id, WorkflowRun.user_id == current_user.id)
        .order_by(desc(WorkflowRun.created_at))
        .limit(30)
    )
    return {"runs": [_serialize_run(r) for r in res.scalars().all()]}


@router.get("/runs/{run_id}")
async def get_workflow_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.user_id == current_user.id)
    )
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    return _serialize_run(run)


@router.post("/runs/{run_id}/approve")
async def approve_workflow_run(
    run_id: str,
    req: WorkflowApprovalRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.user_id == current_user.id)
    )
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    if run.status != "AWAITING_APPROVAL":
        raise HTTPException(status_code=400, detail="Workflow run is not awaiting approval")

    wf_res = await db.execute(select(Workflow).where(Workflow.id == run.workflow_id))
    wf = wf_res.scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Parent workflow not found")

    pending_nid = (run.pending_approval or {}).get("node_id")
    tools_map = await orchestrator._load_tools_map(db)
    updated_run = await workflow_executor.execute_workflow(
        db,
        workflow=wf,
        user_id=current_user.id,
        trigger_source=run.trigger_source,
        existing_run=run,
        approved_node_id=pending_nid if req.decision == "approve" else None,
        rejected_node_id=pending_nid if req.decision == "reject" else None,
        tools_map=tools_map,
    )
    return _serialize_run(updated_run)


@router.post("/marketplace/{template_id}/clone", status_code=201)
async def clone_marketplace_template(
    template_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tpl = next((t for t in STARTER_WORKFLOW_TEMPLATES if t.get("id") == template_id), None)
    if not tpl:
        raise HTTPException(status_code=404, detail="Workflow template not found")
    wf = Workflow(
        id=gen_id("wf"),
        user_id=current_user.id,
        name=tpl["name"],
        description=tpl.get("description", ""),
        trigger_type=tpl.get("trigger_type", "manual"),
        schedule_cron=tpl.get("schedule_cron"),
        schedule_interval_minutes=tpl.get("schedule_interval_minutes"),
        webhook_token=secrets.token_urlsafe(24) if tpl.get("trigger_type") == "webhook" else None,
        is_active=True,
        nodes=list(tpl.get("nodes") or []),
        edges=list(tpl.get("edges") or []),
        ai_rationale=tpl.get("ai_rationale", ""),
        created_by_mode="template",
    )
    db.add(wf)
    await db.commit()
    await db.refresh(wf)
    tools_map = await orchestrator._load_tools_map(db)
    return _serialize_workflow(wf, validate_workflow_graph(wf.nodes or [], wf.edges or [], tools_map))


@router.post("/runs/{run_id}/cancel")
async def cancel_workflow_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.user_id == current_user.id)
    )
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    if run.status in ("COMPLETED", "CANCELLED"):
        return _serialize_run(run)
    run.status = "CANCELLED"
    run.error_message = "Cancelled by user."
    run.completed_at = utcnow()
    logs = list(run.execution_logs or [])
    logs.append({"timestamp": utcnow().isoformat(), "node_id": run.current_node_id or "orchestrator", "status": "CANCELLED", "message": "Workflow run cancelled by user."})
    run.execution_logs = logs
    await db.commit()
    await db.refresh(run)
    return _serialize_run(run)


@router.post("/runs/{run_id}/pause")
async def pause_workflow_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.user_id == current_user.id)
    )
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    if run.status in ("COMPLETED", "CANCELLED"):
        raise HTTPException(status_code=400, detail="Cannot pause a completed or cancelled workflow run")
    run.status = "PAUSED"
    run.paused_at = utcnow()
    await db.commit()
    await db.refresh(run)
    return _serialize_run(run)


@router.post("/runs/{run_id}/retry")
async def retry_workflow_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.user_id == current_user.id)
    )
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    wf_res = await db.execute(select(Workflow).where(Workflow.id == run.workflow_id))
    wf = wf_res.scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Parent workflow not found")

    # Clear FAILED and downstream SKIPPED node results so retry re-runs failed steps cleanly
    cleaned_results = {
        nid: info
        for nid, info in (run.node_results or {}).items()
        if isinstance(info, dict) and info.get("status") == "COMPLETED"
    }
    run.node_results = cleaned_results
    run.error_message = None
    run.paused_at = None
    tools_map = await orchestrator._load_tools_map(db)
    updated_run = await workflow_executor.execute_workflow(
        db,
        workflow=wf,
        user_id=current_user.id,
        trigger_source=run.trigger_source,
        existing_run=run,
        tools_map=tools_map,
    )
    return _serialize_run(updated_run)


@router.post("/{workflow_id}/webhook")
async def trigger_workflow_webhook(
    workflow_id: str,
    request: Request,
    x_webhook_token: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Workflow).where(Workflow.id == workflow_id))
    wf = res.scalar_one_or_none()
    if not wf or wf.trigger_type != "webhook" or not wf.webhook_token:
        raise HTTPException(status_code=404, detail="Webhook trigger not enabled on this workflow")
    if not x_webhook_token or not secrets.compare_digest(x_webhook_token, wf.webhook_token):
        raise HTTPException(status_code=401, detail="Invalid X-Webhook-Token")

    try:
        body = await request.json()
        if not isinstance(body, dict):
            body = {"payload": body}
    except Exception:
        body = {}

    tools_map = await orchestrator._load_tools_map(db)
    run = await workflow_executor.execute_workflow(
        db,
        workflow=wf,
        user_id=wf.user_id,
        trigger_source="webhook",
        initial_input=body,
        tools_map=tools_map,
    )
    return _serialize_run(run)
