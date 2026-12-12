"""Agent planning, execution, inspection, approval, and cancellation endpoints."""
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.auth import get_current_user
from backend.app.core.rate_limit import rate_limiter
from backend.app.db.models import (
    AgentTask,
    ApprovalRequest,
    ExecutionLog,
    TaskStep,
    User,
    compute_duration_ms,
)
from backend.app.db.session import get_db
from backend.app.orchestrator.engine import orchestrator
from backend.app.schemas.api import (
    AgentPlanRequest,
    AgentRunRequest,
    ApprovalDecisionRequest,
)


router = APIRouter(prefix="/api/agent", tags=["Agent Orchestrator"])


def _serialize_step(s: TaskStep) -> Dict[str, Any]:
    return {
        "id": s.id,
        "task_id": s.task_id,
        "step_order": s.step_order,
        "description": s.description,
        "dependencies": s.dependencies or [],
        "selected_agent": s.selected_agent,
        "selected_tools": s.selected_tools or [],
        "permission_level": s.permission_level,
        "status": s.status,
        "result": s.result or {},
        "verification_status": s.verification_status,
        "retries": s.retries,
        "error_message": s.error_message,
        "started_at": s.started_at.isoformat() if s.started_at else None,
        "completed_at": s.completed_at.isoformat() if s.completed_at else None,
    }


def _serialize_task(
    task: AgentTask,
    steps: Optional[List[TaskStep]] = None,
    approvals: Optional[List[ApprovalRequest]] = None,
    logs: Optional[List[ExecutionLog]] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "id": task.id,
        "conversation_id": task.conversation_id,
        "goal": task.goal,
        "actual_objective": task.actual_objective,
        "intent_category": task.intent_category,
        "status": task.status,
        "provider": task.provider,
        "model_name": task.model_name,
        "execution_mode": task.execution_mode,
        "selected_agents": task.selected_agents or [],
        "plan_summary": task.plan_summary or [],
        "final_response": task.final_response,
        "verification_report": task.verification_report or {},
        "collaboration_trace": task.collaboration_trace or [],
        "incomplete_items": task.incomplete_items or [],
        "error_message": task.error_message,
        "timeout_seconds": task.timeout_seconds,
        "duration_ms": compute_duration_ms(task.started_at, task.completed_at),
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
    }
    if steps is not None:
        payload["steps"] = [_serialize_step(s) for s in steps]
    if approvals is not None:
        payload["approvals"] = [
            {
                "id": a.id,
                "step_id": a.step_id,
                "tool_id": a.tool_id,
                "permission_level": a.permission_level,
                "action_summary": a.action_summary,
                "proposed_payload": a.proposed_payload,
                "status": a.status,
                "decision_note": a.decision_note,
                "created_at": a.created_at.isoformat() if a.created_at else None,
                "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            }
            for a in approvals
        ]
    if logs is not None:
        payload["logs"] = [
            {
                "id": lg.id,
                "stage": lg.stage,
                "agent_name": lg.agent_name,
                "tool_id": lg.tool_id,
                "permission_level": lg.permission_level,
                "status": lg.status,
                "message": lg.message,
                "details": lg.details,
                "timestamp": lg.timestamp.isoformat() if lg.timestamp else None,
            }
            for lg in logs
        ]
    return payload


async def _load_full_task_response(
    db: AsyncSession, task: AgentTask
) -> Dict[str, Any]:
    s_res = await db.execute(
        select(TaskStep).where(TaskStep.task_id == task.id).order_by(TaskStep.step_order.asc())
    )
    a_res = await db.execute(
        select(ApprovalRequest)
        .where(ApprovalRequest.task_id == task.id)
        .order_by(ApprovalRequest.created_at.asc())
    )
    l_res = await db.execute(
        select(ExecutionLog)
        .where(ExecutionLog.task_id == task.id)
        .order_by(ExecutionLog.timestamp.asc())
    )
    return _serialize_task(
        task,
        steps=list(s_res.scalars().all()),
        approvals=list(a_res.scalars().all()),
        logs=list(l_res.scalars().all()),
    )


@router.get("/agents")
async def list_specialized_agents(
    current_user: User = Depends(get_current_user),
):
    from backend.app.agents.router import agent_router
    return {"agents": agent_router.list_agent_specs()}


@router.post("/plan")
async def plan_agent_task(
    req: AgentPlanRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rate_limiter.check(f"agent_plan:{current_user.id}")
    return await orchestrator.preview_plan(
        db,
        user_id=current_user.id,
        goal=req.goal,
        document_ids=req.document_ids,
        execution_mode=req.execution_mode,
        provider=req.provider,
        model_name=req.model_name,
    )


@router.post("/run")
async def run_agent_task(
    req: AgentRunRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rate_limiter.check(f"agent_run:{current_user.id}")
    task = await orchestrator.create_and_maybe_run(
        db,
        user_id=current_user.id,
        goal=req.goal,
        conversation_id=req.conversation_id,
        document_ids=req.document_ids,
        execution_mode=req.execution_mode,
        provider=req.provider,
        model_name=req.model_name,
        execute_immediately=req.execute_immediately,
        plan_override=req.plan_override,
        timeout_seconds=req.timeout_seconds,
        background=req.background,
    )
    return await _load_full_task_response(db, task)


@router.post("/tasks/{task_id}/execute")
async def execute_pending_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(AgentTask).where(AgentTask.id == task_id, AgentTask.user_id == current_user.id)
    )
    task = res.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task = await orchestrator.execute_task(db, task.id)
    return await _load_full_task_response(db, task)


@router.get("/tasks")
async def list_agent_tasks(
    status: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = (
        select(AgentTask)
        .where(AgentTask.user_id == current_user.id)
        .order_by(desc(AgentTask.created_at))
        .limit(limit)
    )
    if status:
        q = q.where(AgentTask.status == status.upper())
    res = await db.execute(q)
    tasks = list(res.scalars().all())
    return {"tasks": [_serialize_task(t) for t in tasks]}


@router.get("/tasks/{task_id}")
async def get_agent_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(AgentTask).where(AgentTask.id == task_id, AgentTask.user_id == current_user.id)
    )
    task = res.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return await _load_full_task_response(db, task)


@router.post("/tasks/{task_id}/approve")
async def approve_agent_task(
    task_id: str,
    req: ApprovalDecisionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        task = await orchestrator.handle_approval(
            db,
            task_id=task_id,
            user_id=current_user.id,
            decision=req.decision,
            decision_note=req.decision_note,
            approval_id=req.approval_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return await _load_full_task_response(db, task)


@router.post("/tasks/{task_id}/cancel")
async def cancel_agent_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        task = await orchestrator.cancel_task(db, task_id, user_id=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return await _load_full_task_response(db, task)
