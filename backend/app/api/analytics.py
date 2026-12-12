"""Real persisted Analytics & ZENITH Guard Security Center APIs."""
from collections import Counter
from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.auth import get_current_user
from backend.app.config import settings
from backend.app.db.models import (
    AgentTask,
    ApprovalRequest,
    ExecutionLog,
    MemoryRecord,
    ModelConfiguration,
    PermissionPolicy,
    ProductivityItem,
    TaskStep,
    ToolConnection,
    UploadedDocument,
    User,
    Workflow,
    WorkflowRun,
    compute_duration_ms,
)
from backend.app.db.session import get_db

router = APIRouter(tags=["Analytics & Security"])


@router.get("/api/analytics/overview")
async def analytics_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Computes real platform metrics strictly from persisted database rows for the current user."""
    wf_res = await db.execute(select(Workflow).where(Workflow.user_id == current_user.id))
    workflows = list(wf_res.scalars().all())
    wf_by_id = {w.id: w.name for w in workflows}

    run_res = await db.execute(select(WorkflowRun).where(WorkflowRun.user_id == current_user.id))
    runs = list(run_res.scalars().all())

    task_res = await db.execute(select(AgentTask).where(AgentTask.user_id == current_user.id))
    tasks = list(task_res.scalars().all())
    task_ids = [t.id for t in tasks]

    steps: List[TaskStep] = []
    if task_ids:
        step_res = await db.execute(select(TaskStep).where(TaskStep.task_id.in_(task_ids)))
        steps = list(step_res.scalars().all())

    log_res = await db.execute(
        select(ExecutionLog)
        .where(ExecutionLog.user_id == current_user.id)
        .order_by(desc(ExecutionLog.timestamp))
        .limit(120)
    )
    logs = list(log_res.scalars().all())

    doc_res = await db.execute(select(UploadedDocument).where(UploadedDocument.user_id == current_user.id))
    docs = list(doc_res.scalars().all())

    mem_res = await db.execute(select(MemoryRecord).where(MemoryRecord.user_id == current_user.id))
    memories = list(mem_res.scalars().all())

    prod_res = await db.execute(select(ProductivityItem).where(ProductivityItem.user_id == current_user.id))
    prod_items = list(prod_res.scalars().all())

    conn_res = await db.execute(select(ToolConnection))
    conns = list(conn_res.scalars().all())

    task_durations = [d for d in (compute_duration_ms(t.started_at, t.completed_at) for t in tasks) if d is not None]
    run_durations = [d for d in (compute_duration_ms(r.started_at, r.completed_at) for r in runs) if d is not None]

    agent_counter: Counter[str] = Counter()
    for s in steps:
        if s.selected_agent:
            agent_counter[s.selected_agent] += 1

    wf_perf_map: Dict[str, Dict[str, Any]] = {}
    for r in runs:
        wname = wf_by_id.get(r.workflow_id, r.workflow_id)
        entry = wf_perf_map.setdefault(
            r.workflow_id,
            {"workflow_id": r.workflow_id, "name": wname, "runs": 0, "completed": 0, "failed": 0, "_durs": []},
        )
        entry["runs"] += 1
        if r.status == "COMPLETED":
            entry["completed"] += 1
        elif r.status == "FAILED":
            entry["failed"] += 1
        dur = compute_duration_ms(r.started_at, r.completed_at)
        if dur is not None:
            entry["_durs"].append(dur)

    workflow_performance = [
        {
            "workflow_id": v["workflow_id"],
            "name": v["name"],
            "runs": v["runs"],
            "completed": v["completed"],
            "failed": v["failed"],
            "avg_duration_ms": int(sum(v["_durs"]) / len(v["_durs"])) if v["_durs"] else None,
        }
        for v in wf_perf_map.values()
    ]

    wf_completed = sum(1 for r in runs if r.status == "COMPLETED")
    wf_failed = sum(1 for r in runs if r.status == "FAILED")
    t_completed = sum(1 for t in tasks if t.status == "COMPLETED")
    t_failed = sum(1 for t in tasks if t.status == "FAILED")

    from backend.app.agents.router import agent_router
    registered_agents = agent_router.list_agent_specs()

    recent_errors = [
        {
            "id": lg.id,
            "stage": lg.stage,
            "agent_name": lg.agent_name,
            "status": lg.status,
            "message": lg.message,
            "timestamp": lg.timestamp.isoformat() if lg.timestamp else None,
        }
        for lg in logs
        if lg.status in ("ERROR", "WARN")
    ][:15]

    agent_top = [{"agent": k, "executions": v} for k, v in agent_counter.most_common(10)]

    return {
        "kpis": {
            "total_workflows": len(workflows),
            "active_workflows": sum(1 for w in workflows if w.is_active),
            "total_workflow_runs": len(runs),
            "workflow_success_count": wf_completed,
            "workflow_failed_count": wf_failed,
            "avg_workflow_duration_ms": int(sum(run_durations) / len(run_durations)) if run_durations else None,
            "total_tasks": len(tasks),
            "task_success_count": t_completed,
            "task_failed_count": t_failed,
            "avg_task_duration_ms": int(sum(task_durations) / len(task_durations)) if task_durations else None,
            "successful_executions": wf_completed + t_completed,
            "failed_executions": wf_failed + t_failed,
            "registered_agents": len(registered_agents),
            "active_agents": len(agent_counter),
            "connected_integrations": sum(1 for c in conns if c.status == "connected"),
            "simulated_integrations": sum(1 for c in conns if c.status == "simulated"),
            "uploaded_documents": len(docs),
            "memory_records": len(memories),
            "productivity_items": len(prod_items),
        },
        "agent_usage": agent_top,
        "workflow_performance": workflow_performance,
        "recent_errors": recent_errors,
        "charts": {
            "agent_usage_chart": {
                "type": "bar",
                "title": "Most Frequently Executed Agents",
                "labels": [x["agent"] for x in agent_top[:8]] or ["No executions yet"],
                "series_name": "Step Runs",
                "values": [x["executions"] for x in agent_top[:8]] or [0],
            },
            "execution_status_chart": {
                "type": "bar",
                "title": "Execution Outcomes (Tasks + Workflows)",
                "labels": ["Completed", "Failed", "Pending/Running"],
                "series_name": "Executions",
                "values": [
                    wf_completed + t_completed,
                    wf_failed + t_failed,
                    sum(1 for t in tasks if t.status in ("PENDING", "PLANNING", "RUNNING", "AWAITING_APPROVAL"))
                    + sum(1 for r in runs if r.status in ("PENDING", "RUNNING", "AWAITING_APPROVAL", "PAUSED")),
                ],
            },
        },
    }


@router.get("/api/security/overview")
async def security_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Returns real ZENITH Guard RBAC, Fernet encryption, policy, injection, and audit status."""
    pol_res = await db.execute(select(PermissionPolicy))
    policies = [
        {
            "level": p.level,
            "auto_allow": p.auto_allow,
            "requires_approval": p.requires_approval,
            "description": p.description,
        }
        for p in pol_res.scalars().all()
    ]

    apr_res = await db.execute(
        select(ApprovalRequest)
        .where(ApprovalRequest.user_id == current_user.id)
        .order_by(desc(ApprovalRequest.created_at))
        .limit(20)
    )
    approvals = list(apr_res.scalars().all())

    doc_res = await db.execute(select(UploadedDocument).where(UploadedDocument.user_id == current_user.id))
    docs = list(doc_res.scalars().all())
    flagged_docs = [
        {
            "id": d.id,
            "filename": d.filename,
            "warnings_count": len(d.injection_warnings or []),
            "warnings": (d.injection_warnings or [])[:3],
        }
        for d in docs
        if d.injection_warnings
    ]

    mod_res = await db.execute(select(ModelConfiguration))
    encrypted_models = sum(1 for m in mod_res.scalars().all() if m.api_key_encrypted)

    conn_res = await db.execute(select(ToolConnection))
    encrypted_oauth = sum(
        1
        for c in conn_res.scalars().all()
        if any(
            str(v).startswith("fernet:")
            for v in (c.config_meta or {}).values()
            if isinstance(v, str)
        )
    )

    log_res = await db.execute(
        select(ExecutionLog)
        .where(ExecutionLog.user_id == current_user.id)
        .order_by(desc(ExecutionLog.timestamp))
        .limit(40)
    )
    audit_events = [
        {
            "id": lg.id,
            "stage": lg.stage,
            "agent_name": lg.agent_name,
            "permission_level": lg.permission_level,
            "status": lg.status,
            "message": lg.message,
            "timestamp": lg.timestamp.isoformat() if lg.timestamp else None,
        }
        for lg in log_res.scalars().all()
    ][:20]

    return {
        "rbac_role": current_user.role,
        "user_email": current_user.email,
        "rate_limit_per_minute": settings.rate_limit_per_minute,
        "encrypted_provider_keys": encrypted_models,
        "encrypted_oauth_tokens": encrypted_oauth,
        "injection_alerts_total": sum(d["warnings_count"] for d in flagged_docs),
        "flagged_documents": flagged_docs,
        "pending_approvals_count": sum(1 for a in approvals if a.status == "PENDING"),
        "policies": policies,
        "audit_events": audit_events,
    }
