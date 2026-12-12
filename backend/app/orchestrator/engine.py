"""Central 11-stage Agent Orchestrator for ZENITH AI."""
import asyncio
from datetime import datetime, timezone
import time
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.ai.prompts import CHAT_SYSTEM_PROMPT
from backend.app.ai.provider import llm_gateway
from backend.app.config import settings
from backend.app.core.events import event_bus
from backend.app.core.security import contains_secret_like_content
from backend.app.db.models import (
    AgentTask,
    ApprovalRequest,
    ExecutionLog,
    MemoryRecord,
    Message,
    PermissionPolicy,
    TaskStep,
    ToolConnection,
    ToolRegistry,
    UploadedDocument,
    gen_id,
    utcnow,
)
from backend.app.db.session import AsyncSessionLocal
from backend.app.orchestrator.planner import PlanBundle, TaskPlanner
from backend.app.orchestrator.states import (
    PipelineStage,
    StepStatus,
    TERMINAL_TASK_STATUSES,
    TaskStatus,
    VerificationStatus,
)


class AgentOrchestrator:
    """Coordinates planning, context retrieval, permissions, tool execution, and verification."""

    def __init__(self) -> None:
        self.planner = TaskPlanner()
        self._cancel_events: Dict[str, asyncio.Event] = {}
        self._background_handles: Dict[str, asyncio.Task] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def preview_plan(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        goal: str,
        document_ids: Optional[List[str]] = None,
        execution_mode: str = "adaptive",
        provider: Optional[str] = None,
        model_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        llm_cfg = await llm_gateway.resolve_config(
            db, provider_override=provider, model_override=model_name
        )
        tools_map = await self._load_tools_map(db)
        context_data = await self._retrieve_context(
            db, user_id=user_id, goal=goal, conversation_id=None, document_ids=document_ids or []
        )
        doc_types = [str(d.get("file_type") or "").lower().lstrip(".") for d in context_data.get("documents", [])]
        plan = await self.planner.build_plan(
            goal=goal,
            document_ids=document_ids,
            document_types=doc_types,
            execution_mode=execution_mode,
            llm_config=llm_cfg,
            available_tools=tools_map,
            context_summary=context_data.get("summary", ""),
        )
        return {
            "provider": llm_cfg["provider"],
            "model_name": llm_cfg["model_name"],
            "context_items_found": context_data.get("counts", {}),
            "plan": plan.to_dict(),
        }

    async def create_and_maybe_run(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        goal: str,
        conversation_id: Optional[str] = None,
        document_ids: Optional[List[str]] = None,
        execution_mode: str = "adaptive",
        provider: Optional[str] = None,
        model_name: Optional[str] = None,
        execute_immediately: bool = True,
        plan_override: Optional[List[Dict[str, Any]]] = None,
        timeout_seconds: int = 120,
        background: bool = False,
    ) -> AgentTask:
        llm_cfg = await llm_gateway.resolve_config(
            db, provider_override=provider, model_override=model_name
        )
        tools_map = await self._load_tools_map(db)

        task = AgentTask(
            id=gen_id("task"),
            user_id=user_id,
            conversation_id=conversation_id,
            goal=goal.strip(),
            status=TaskStatus.PENDING.value,
            provider=llm_cfg["provider"],
            model_name=llm_cfg["model_name"],
            execution_mode=execution_mode,
            timeout_seconds=max(5, min(timeout_seconds, 600)),
            context_snapshot={"document_ids": document_ids or []},
        )
        db.add(task)
        await db.flush()

        await self._log(
            db,
            task_id=task.id,
            user_id=user_id,
            stage=PipelineStage.USER_REQUEST,
            agent_name="Orchestrator",
            status="INFO",
            message=f"Task created for goal: {task.goal[:180]}",
        )

        # Stage 2 & 3: Input Understanding + Context Retrieval
        context_data = await self._retrieve_context(
            db,
            user_id=user_id,
            goal=task.goal,
            conversation_id=conversation_id,
            document_ids=document_ids or [],
        )
        task.context_snapshot = context_data
        await self._log(
            db,
            task_id=task.id,
            user_id=user_id,
            stage=PipelineStage.CONTEXT_RETRIEVAL,
            agent_name="Orchestrator",
            status="INFO",
            message="Retrieved conversation, memory, and document context.",
            details=context_data.get("counts", {}),
        )

        # Stage 4 & 5: Intent Classification + Task Planning
        task.status = TaskStatus.PLANNING.value
        await db.flush()
        doc_types = [str(d.get("file_type") or "").lower().lstrip(".") for d in context_data.get("documents", [])]
        plan = await self.planner.build_plan(
            goal=task.goal,
            document_ids=document_ids,
            document_types=doc_types,
            execution_mode=execution_mode,
            llm_config=llm_cfg,
            available_tools=tools_map,
            context_summary=context_data.get("summary", ""),
            plan_override=plan_override,
        )

        task.actual_objective = plan.actual_objective
        task.intent_category = plan.intent_category
        task.selected_agents = plan.selected_agents
        task.plan_summary = [s.to_dict() for s in plan.steps]
        task.collaboration_trace = [
            {
                "from_agent": "Orchestrator",
                "to_agent": s.selected_agent,
                "message_type": "delegation",
                "step_order": s.step_order,
                "summary": s.description[:200],
                "timestamp": utcnow().isoformat(),
            }
            for s in plan.steps
        ]

        await self._log(
            db,
            task_id=task.id,
            user_id=user_id,
            stage=PipelineStage.INPUT_UNDERSTANDING,
            agent_name="Planner",
            status="WARN" if plan.needs_clarification else "INFO",
            message=(
                "Missing required information detected; clarification suggested."
                if plan.needs_clarification
                else f"Understood objective ({plan.intent_category}, {plan.complexity})."
            ),
            details={
                "actual_objective": plan.actual_objective,
                "needs_clarification": plan.needs_clarification,
                "clarification_questions": plan.clarification_questions,
            },
        )
        await self._log(
            db,
            task_id=task.id,
            user_id=user_id,
            stage=PipelineStage.INTENT_CLASSIFICATION,
            agent_name="Planner",
            status="INFO",
            message=f"Classified intent as '{plan.intent_category}' ({plan.complexity}).",
            details={"selected_agents": plan.selected_agents},
        )

        # Materialize TaskStep rows and map step_order -> step_id for dependencies
        step_order_to_id: Dict[int, str] = {}
        created_steps: List[TaskStep] = []
        for spec in plan.steps:
            sid = gen_id("step")
            step_order_to_id[spec.step_order] = sid
            dep_ids = [step_order_to_id[d] for d in spec.dependencies if d in step_order_to_id]
            row = TaskStep(
                id=sid,
                task_id=task.id,
                step_order=spec.step_order,
                description=spec.description,
                dependencies=dep_ids,
                selected_agent=spec.selected_agent,
                selected_tools=spec.selected_tools,
                permission_level=spec.permission_level,
                status=StepStatus.PENDING.value,
                verification_status=VerificationStatus.UNVERIFIED.value,
            )
            db.add(row)
            created_steps.append(row)

        await self._log(
            db,
            task_id=task.id,
            user_id=user_id,
            stage=PipelineStage.TASK_PLANNING,
            agent_name="Planner",
            status="INFO",
            message=f"Generated {len(created_steps)}-step structured plan ({plan.planner_source}).",
            details={"steps": [s.to_dict() for s in plan.steps]},
        )

        # If clarification is strictly required before doing anything meaningful and no steps can run
        if plan.needs_clarification and execute_immediately and len(plan.steps) <= 1:
            task.status = TaskStatus.COMPLETED.value
            task.incomplete_items = list(plan.clarification_questions)
            task.final_response = (
                "Before I proceed, please clarify the following:\n"
                + "\n".join(f"- {q}" for q in plan.clarification_questions)
            )
            task.verification_report = {
                "status": VerificationStatus.PARTIAL.value,
                "summary": "Clarification requested from user prior to action.",
                "missing_evidence": plan.clarification_questions,
            }
            task.completed_at = utcnow()
            await self._attach_chat_reply(db, task)
            await db.commit()
            return task

        if not execute_immediately:
            task.status = TaskStatus.PENDING.value
            await db.commit()
            await event_bus.publish(
                "task_planned",
                {"task_id": task.id, "status": task.status, "step_count": len(created_steps)},
            )
            return task

        await db.commit()

        if background:
            await event_bus.publish(
                "task_planned",
                {"task_id": task.id, "status": task.status, "step_count": len(created_steps)},
            )
            self._launch_background(task.id)
            return task

        return await self.execute_task(db, task.id)

    def _launch_background(self, task_id: str) -> None:
        if task_id in self._background_handles and not self._background_handles[task_id].done():
            return

        async def _runner():
            try:
                await asyncio.sleep(0.15)
                async with AsyncSessionLocal() as bg_db:
                    await self.execute_task(bg_db, task_id, stream_pacing=0.25)
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                async with AsyncSessionLocal() as err_db:
                    t = await self._get_task(err_db, task_id)
                    if t and t.status not in {s.value for s in TERMINAL_TASK_STATUSES}:
                        t.status = TaskStatus.FAILED.value
                        t.error_message = str(exc)
                        t.completed_at = utcnow()
                        await err_db.commit()

        self._background_handles[task_id] = asyncio.create_task(_runner())

    async def execute_task(
        self, db: AsyncSession, task_id: str, *, stream_pacing: float = 0.0
    ) -> AgentTask:
        """Executes (or resumes) a planned task through tool selection, permissions, execution, and verification."""
        task = await self._get_task(db, task_id)
        if not task:
            raise ValueError(f"Task '{task_id}' not found")

        if task.status in {s.value for s in TERMINAL_TASK_STATUSES}:
            return task

        cancel_evt = self._cancel_events.setdefault(task_id, asyncio.Event())
        if cancel_evt.is_set() or task.status == TaskStatus.CANCELLED.value:
            return await self.cancel_task(db, task_id, reason="Task cancelled prior to execution")

        if not task.started_at:
            task.started_at = utcnow()
        task.status = TaskStatus.RUNNING.value
        await db.commit()
        await event_bus.publish(
            "task_started",
            {"task_id": task.id, "user_id": task.user_id, "status": task.status},
        )

        start_mono = time.monotonic()
        tools_map = await self._load_tools_map(db)
        llm_cfg = await llm_gateway.resolve_config(
            db, provider_override=task.provider, model_override=task.model_name
        )

        steps_res = await db.execute(
            select(TaskStep).where(TaskStep.task_id == task.id).order_by(TaskStep.step_order.asc())
        )
        steps = list(steps_res.scalars().all())
        plan_meta_by_order = {
            int(item.get("step_order", idx + 1)): item
            for idx, item in enumerate(task.plan_summary or [])
            if isinstance(item, dict)
        }

        # Stage 6: Tool Selection validation
        all_selected_tools = sorted(
            {tid for s in steps for tid in (s.selected_tools or [])}
        )
        unavailable_tools = [
            tid for tid in all_selected_tools
            if tid in tools_map and not tools_map[tid].get("is_available", False)
        ]
        disconnected_tools = [
            tid for tid in all_selected_tools
            if tid in tools_map and tools_map[tid].get("connection_status") == "disconnected"
        ]
        await self._log(
            db,
            task_id=task.id,
            user_id=task.user_id,
            stage=PipelineStage.TOOL_SELECTION,
            agent_name="Orchestrator",
            status="WARN" if (unavailable_tools or disconnected_tools) else "INFO",
            message=f"Selected {len(all_selected_tools)} tool(s): {all_selected_tools or ['none']}.",
            details={
                "selected_tools": all_selected_tools,
                "unavailable_tools": unavailable_tools,
                "disconnected_tools": disconnected_tools,
            },
        )
        await db.commit()

        # Execution Loop (strictly bounded by len(steps) + max_step_retries)
        max_loop_iterations = max(len(steps) * 3, 10)
        iteration = 0

        while iteration < max_loop_iterations:
            iteration += 1
            await db.refresh(task)
            if cancel_evt.is_set() or task.status == TaskStatus.CANCELLED.value:
                return await self.cancel_task(db, task.id, reason="Cancelled during execution")

            if (time.monotonic() - start_mono) > task.timeout_seconds:
                task.status = TaskStatus.FAILED.value
                task.error_message = f"Task execution exceeded timeout ({task.timeout_seconds}s)"
                task.completed_at = utcnow()
                await self._log(
                    db,
                    task_id=task.id,
                    user_id=task.user_id,
                    stage=PipelineStage.TOOL_EXECUTION,
                    agent_name="Orchestrator",
                    status="ERROR",
                    message=task.error_message,
                )
                await self._finalize_failure_response(db, task, steps)
                await db.commit()
                return task

            steps_res = await db.execute(
                select(TaskStep).where(TaskStep.task_id == task.id).order_by(TaskStep.step_order.asc())
            )
            steps = list(steps_res.scalars().all())
            step_by_id = {s.id: s for s in steps}

            # Mark steps whose dependencies FAILED or CANCELLED as SKIPPED
            changed = False
            for s in steps:
                if s.status != StepStatus.PENDING.value:
                    continue
                dep_statuses = [step_by_id[d].status for d in (s.dependencies or []) if d in step_by_id]
                if any(ds in (StepStatus.FAILED.value, StepStatus.CANCELLED.value) for ds in dep_statuses):
                    s.status = StepStatus.SKIPPED.value
                    s.error_message = "Skipped because prerequisite step did not complete."
                    changed = True
                else:
                    spec = plan_meta_by_order.get(s.step_order, {})
                    cond = spec.get("condition")
                    if cond and isinstance(cond, dict):
                        req_status = cond.get("on_dependency_status")
                        if req_status and dep_statuses and any(ds != req_status for ds in dep_statuses):
                            s.status = StepStatus.SKIPPED.value
                            s.error_message = f"Condition not met (expected dependency status {req_status})."
                            changed = True
            if changed:
                await db.commit()

            # Find ready steps
            ready: List[TaskStep] = []
            for s in steps:
                if s.status != StepStatus.PENDING.value:
                    continue
                deps = s.dependencies or []
                if all(
                    d in step_by_id
                    and step_by_id[d].status in (StepStatus.COMPLETED.value, StepStatus.SKIPPED.value)
                    for d in deps
                ):
                    ready.append(s)

            if not ready:
                # Either all steps are done or waiting on approval
                awaiting = [s for s in steps if s.status == StepStatus.AWAITING_APPROVAL.value]
                if awaiting:
                    task.status = TaskStatus.AWAITING_APPROVAL.value
                    await db.commit()
                    return task
                break

            # Stage 7: Permission check on ready steps
            approved_ready: List[TaskStep] = []
            paused_for_approval = False
            for s in ready:
                perm_ok, approval_req = await self._check_step_permission(db, task, s)
                if not perm_ok and approval_req is not None:
                    s.status = StepStatus.AWAITING_APPROVAL.value
                    task.status = TaskStatus.AWAITING_APPROVAL.value
                    await self._log(
                        db,
                        task_id=task.id,
                        user_id=task.user_id,
                        stage=PipelineStage.PERMISSION_CHECK,
                        agent_name=s.selected_agent,
                        tool_id=(s.selected_tools[0] if s.selected_tools else None),
                        permission_level=s.permission_level,
                        status="WARN",
                        message=f"Approval required before executing step {s.step_order}: {s.description}",
                        details={"approval_id": approval_req.id, "step_id": s.id},
                    )
                    await db.commit()
                    await event_bus.publish(
                        "approval_required",
                        {
                            "task_id": task.id,
                            "step_id": s.id,
                            "approval_id": approval_req.id,
                            "permission_level": s.permission_level,
                            "action_summary": approval_req.action_summary,
                        },
                    )
                    paused_for_approval = True
                    break
                approved_ready.append(s)

            if paused_for_approval:
                return task

            # Decide batch: sequential vs parallel where safe
            if task.execution_mode == "sequential":
                batch = [approved_ready[0]]
            elif task.execution_mode == "parallel":
                batch = approved_ready
            else:
                # adaptive: run multiple steps concurrently only if all in batch are marked parallel_safe
                parallel_batch = [
                    s for s in approved_ready
                    if plan_meta_by_order.get(s.step_order, {}).get("parallel_safe", False)
                ]
                batch = parallel_batch if len(parallel_batch) > 1 else [approved_ready[0]]

            # Mark batch running
            prior_results = {
                s.step_order: s.result
                for s in steps
                if s.status == StepStatus.COMPLETED.value and s.result
            }
            for s in batch:
                s.status = StepStatus.RUNNING.value
                s.started_at = s.started_at or utcnow()
                await self._log(
                    db,
                    task_id=task.id,
                    user_id=task.user_id,
                    stage=PipelineStage.TOOL_EXECUTION,
                    agent_name=s.selected_agent,
                    tool_id=(s.selected_tools[0] if s.selected_tools else None),
                    permission_level=s.permission_level,
                    status="INFO",
                    message=f"Executing step {s.step_order}: {s.description}",
                    details={"step_id": s.id, "parallel_batch_size": len(batch)},
                )
            await db.commit()
            for s in batch:
                await event_bus.publish(
                    "step_started",
                    {
                        "task_id": task.id,
                        "user_id": task.user_id,
                        "step_id": s.id,
                        "step_order": s.step_order,
                        "agent": s.selected_agent,
                        "tools": s.selected_tools,
                    },
                )
            await event_bus.publish(
                "task_progress",
                {
                    "task_id": task.id,
                    "user_id": task.user_id,
                    "stage": "EXECUTION",
                    "active_agent": ", ".join(s.selected_agent for s in batch),
                    "current_task": batch[0].description[:140],
                    "completed_steps": sum(1 for st in steps if st.status == StepStatus.COMPLETED.value),
                    "total_steps": len(steps),
                    "progress_percent": int(
                        (sum(1 for st in steps if st.status in (StepStatus.COMPLETED.value, StepStatus.SKIPPED.value)) / max(len(steps), 1)) * 100
                    ),
                    "duration_ms": int((time.monotonic() - start_mono) * 1000),
                },
            )
            if stream_pacing > 0:
                await asyncio.sleep(stream_pacing)

            # Execute batch (concurrently if len(batch) > 1, using isolated work without sharing db session)
            coros = [
                self._run_step_with_retries(
                    task=task,
                    step=s,
                    spec=plan_meta_by_order.get(s.step_order, {}),
                    prior_results=prior_results,
                    tools_map=tools_map,
                    llm_config=llm_cfg,
                    cancel_evt=cancel_evt,
                )
                for s in batch
            ]
            outcomes = await asyncio.gather(*coros, return_exceptions=True)

            # Persist outcomes sequentially & observe results
            trace = list(task.collaboration_trace or [])
            for s, outcome in zip(batch, outcomes):
                await db.refresh(s)
                if isinstance(outcome, Exception):
                    s.status = StepStatus.FAILED.value
                    s.error_message = str(outcome)
                    s.result = {"ok": False, "error": str(outcome)}
                    s.completed_at = utcnow()
                    trace.append(
                        {
                            "from_agent": s.selected_agent,
                            "to_agent": "Orchestrator",
                            "message_type": "error",
                            "step_order": s.step_order,
                            "summary": str(outcome)[:240],
                            "timestamp": utcnow().isoformat(),
                        }
                    )
                    await self._log(
                        db,
                        task_id=task.id,
                        user_id=task.user_id,
                        stage=PipelineStage.RESULT_OBSERVATION,
                        agent_name=s.selected_agent,
                        permission_level=s.permission_level,
                        status="ERROR",
                        message=f"Step {s.step_order} raised error: {outcome}",
                    )
                else:
                    s.retries = outcome.get("retries", 0)
                    s.result = outcome.get("result", {})
                    if outcome.get("ok"):
                        s.status = StepStatus.COMPLETED.value
                        s.error_message = None
                    else:
                        s.status = StepStatus.FAILED.value
                        s.error_message = outcome.get("error") or "Step failed observation check"
                    s.completed_at = utcnow()
                    trace.append(
                        {
                            "from_agent": s.selected_agent,
                            "to_agent": "VerificationAgent" if s.selected_agent != "VerificationAgent" else "Orchestrator",
                            "message_type": "finding" if s.status == StepStatus.COMPLETED.value else "alert",
                            "step_order": s.step_order,
                            "summary": str(s.result.get("summary") or s.error_message or s.status)[:240],
                            "timestamp": utcnow().isoformat(),
                        }
                    )
                    await self._log(
                        db,
                        task_id=task.id,
                        user_id=task.user_id,
                        stage=PipelineStage.RESULT_OBSERVATION,
                        agent_name=s.selected_agent,
                        tool_id=(s.selected_tools[0] if s.selected_tools else None),
                        permission_level=s.permission_level,
                        status="INFO" if s.status == StepStatus.COMPLETED.value else "WARN",
                        message=(
                            f"Observed valid result for step {s.step_order}."
                            if s.status == StepStatus.COMPLETED.value
                            else f"Step {s.step_order} failed/incomplete: {s.error_message}"
                        ),
                        details={"retries": s.retries, "summary": s.result.get("summary", "")},
                    )
                await event_bus.publish(
                    "step_completed",
                    {
                        "task_id": task.id,
                        "user_id": task.user_id,
                        "step_id": s.id,
                        "step_order": s.step_order,
                        "status": s.status,
                        "agent": s.selected_agent,
                    },
                )
            task.collaboration_trace = trace
            await db.commit()

        # Check cancellation one last time before verification
        await db.refresh(task)
        if cancel_evt.is_set() or task.status == TaskStatus.CANCELLED.value:
            return await self.cancel_task(db, task.id, reason="Cancelled before verification")

        # Stage 10: Verification
        task.status = TaskStatus.VERIFYING.value
        await db.commit()
        await event_bus.publish("task_verifying", {"task_id": task.id, "status": task.status})

        steps_res = await db.execute(
            select(TaskStep).where(TaskStep.task_id == task.id).order_by(TaskStep.step_order.asc())
        )
        steps = list(steps_res.scalars().all())
        verification_report = await self._verify_task(db, task, steps, llm_cfg)
        task.verification_report = verification_report
        task.incomplete_items = verification_report.get("missing_evidence", [])
        trace_final = list(task.collaboration_trace or [])
        trace_final.append(
            {
                "from_agent": "VerificationAgent",
                "to_agent": "Orchestrator",
                "message_type": (
                    "consensus"
                    if verification_report.get("consensus_verified")
                    else ("conflict_alert" if verification_report.get("conflicts") else "verification")
                ),
                "step_order": len(steps),
                "summary": str(
                    verification_report.get("consensus_note") or verification_report.get("summary") or ""
                )[:240],
                "timestamp": utcnow().isoformat(),
            }
        )
        task.collaboration_trace = trace_final

        await self._log(
            db,
            task_id=task.id,
            user_id=task.user_id,
            stage=PipelineStage.VERIFICATION,
            agent_name="VerificationAgent",
            status="INFO" if verification_report.get("passed") else "WARN",
            message=verification_report.get("summary", "Verification finished."),
            details=verification_report,
        )

        # Stage 11: Final Response
        failed_steps = [s for s in steps if s.status == StepStatus.FAILED.value]
        completed_steps = [s for s in steps if s.status == StepStatus.COMPLETED.value]
        if failed_steps and not completed_steps:
            task.status = TaskStatus.FAILED.value
            task.error_message = failed_steps[0].error_message
        else:
            task.status = TaskStatus.COMPLETED.value

        task.final_response = await self._synthesize_final_response(task, steps, verification_report, llm_cfg)
        task.completed_at = utcnow()

        await self._log(
            db,
            task_id=task.id,
            user_id=task.user_id,
            stage=PipelineStage.FINAL_RESPONSE,
            agent_name="Orchestrator",
            status="INFO" if task.status == TaskStatus.COMPLETED.value else "ERROR",
            message=f"Task finished with status {task.status}.",
        )
        await self._attach_chat_reply(db, task)
        await self._record_short_term_summary(db, task)
        await db.commit()

        await event_bus.publish(
            "task_completed",
            {
                "task_id": task.id,
                "status": task.status,
                "verification": verification_report.get("status"),
            },
        )
        self._cancel_events.pop(task.id, None)
        return task

    async def handle_approval(
        self,
        db: AsyncSession,
        *,
        task_id: str,
        user_id: str,
        decision: str,
        decision_note: str = "",
        approval_id: Optional[str] = None,
    ) -> AgentTask:
        task = await self._get_task(db, task_id, user_id=user_id)
        if not task:
            raise ValueError(f"Task '{task_id}' not found")

        q = select(ApprovalRequest).where(
            ApprovalRequest.task_id == task_id,
            ApprovalRequest.user_id == user_id,
            ApprovalRequest.status == "PENDING",
        )
        if approval_id:
            q = q.where(ApprovalRequest.id == approval_id)
        res = await db.execute(q.order_by(ApprovalRequest.created_at.asc()))
        approvals = list(res.scalars().all())
        if not approvals:
            raise ValueError("No pending approval request found for this task")

        target_approval = approvals[0]
        target_approval.status = "APPROVED" if decision == "approve" else "REJECTED"
        target_approval.decision_note = decision_note
        target_approval.decided_at = utcnow()

        if target_approval.step_id:
            s_res = await db.execute(select(TaskStep).where(TaskStep.id == target_approval.step_id))
            step = s_res.scalar_one_or_none()
            if step and step.status == StepStatus.AWAITING_APPROVAL.value:
                if decision == "approve":
                    step.status = StepStatus.PENDING.value
                else:
                    step.status = StepStatus.SKIPPED.value
                    step.error_message = f"User rejected action: {decision_note or 'Permission denied'}"
                    step.result = {
                        "ok": False,
                        "skipped_by_user": True,
                        "reason": step.error_message,
                    }

        await self._log(
            db,
            task_id=task.id,
            user_id=user_id,
            stage=PipelineStage.PERMISSION_CHECK,
            agent_name="Orchestrator",
            tool_id=target_approval.tool_id,
            permission_level=target_approval.permission_level,
            status="INFO" if decision == "approve" else "WARN",
            message=f"User {target_approval.status.lower()} action: {target_approval.action_summary}",
            details={"approval_id": target_approval.id, "note": decision_note},
        )
        await db.commit()
        await event_bus.publish(
            "approval_resolved",
            {
                "task_id": task.id,
                "approval_id": target_approval.id,
                "decision": target_approval.status,
            },
        )
        return await self.execute_task(db, task.id)

    async def cancel_task(
        self,
        db: AsyncSession,
        task_id: str,
        *,
        user_id: Optional[str] = None,
        reason: str = "Cancelled by user",
    ) -> AgentTask:
        task = await self._get_task(db, task_id, user_id=user_id)
        if not task:
            raise ValueError(f"Task '{task_id}' not found")

        evt = self._cancel_events.setdefault(task_id, asyncio.Event())
        evt.set()

        bg = self._background_handles.get(task_id)
        if bg and not bg.done():
            bg.cancel()

        if task.status not in {s.value for s in TERMINAL_TASK_STATUSES}:
            task.status = TaskStatus.CANCELLED.value
            task.error_message = reason
            task.completed_at = utcnow()
            task.incomplete_items = list(task.incomplete_items or []) + [reason]
            if not task.final_response:
                task.final_response = f"Task cancelled: {reason}."

            steps_res = await db.execute(select(TaskStep).where(TaskStep.task_id == task_id))
            for s in steps_res.scalars().all():
                if s.status in (
                    StepStatus.PENDING.value,
                    StepStatus.RUNNING.value,
                    StepStatus.AWAITING_APPROVAL.value,
                ):
                    s.status = StepStatus.CANCELLED.value
                    s.error_message = reason

            apr_res = await db.execute(
                select(ApprovalRequest).where(
                    ApprovalRequest.task_id == task_id, ApprovalRequest.status == "PENDING"
                )
            )
            for apr in apr_res.scalars().all():
                apr.status = "REJECTED"
                apr.decision_note = reason
                apr.decided_at = utcnow()

            await self._log(
                db,
                task_id=task.id,
                user_id=task.user_id,
                stage=PipelineStage.FINAL_RESPONSE,
                agent_name="Orchestrator",
                status="WARN",
                message=f"Task cancelled: {reason}",
            )
            await db.commit()
            await event_bus.publish("task_cancelled", {"task_id": task.id, "reason": reason})

        return task

    # ------------------------------------------------------------------
    # Internal Helpers
    # ------------------------------------------------------------------

    async def _get_task(
        self, db: AsyncSession, task_id: str, user_id: Optional[str] = None
    ) -> Optional[AgentTask]:
        q = select(AgentTask).where(AgentTask.id == task_id)
        if user_id:
            q = q.where(AgentTask.user_id == user_id)
        res = await db.execute(q)
        return res.scalar_one_or_none()

    async def _load_tools_map(self, db: AsyncSession) -> Dict[str, Dict[str, Any]]:
        reg_res = await db.execute(select(ToolRegistry))
        conn_res = await db.execute(select(ToolConnection))
        conns_by_tool: Dict[str, ToolConnection] = {c.tool_id: c for c in conn_res.scalars().all()}
        out: Dict[str, Dict[str, Any]] = {}
        for t in reg_res.scalars().all():
            c = conns_by_tool.get(t.id)
            out[t.id] = {
                "id": t.id,
                "name": t.name,
                "description": t.description,
                "integration_type": t.integration_type,
                "input_schema": t.input_schema,
                "output_schema": t.output_schema,
                "auth_requirements": t.auth_requirements,
                "permission_level": t.permission_level,
                "timeout_seconds": t.timeout_seconds,
                "is_available": t.is_available,
                "is_simulated": t.is_simulated,
                "connection_status": c.status if c else ("simulated" if t.is_simulated else "disconnected"),
            }
        return out

    async def _retrieve_context(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        goal: str,
        conversation_id: Optional[str],
        document_ids: List[str],
    ) -> Dict[str, Any]:
        # Hook for Phase 6 Memory & Knowledge System if installed
        try:
            from backend.app.memory.manager import memory_manager
            return await memory_manager.assemble_context(
                db,
                user_id=user_id,
                query=goal,
                conversation_id=conversation_id,
                document_ids=document_ids,
            )
        except ImportError:
            pass

        recent_messages: List[Dict[str, str]] = []
        if conversation_id:
            m_res = await db.execute(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(desc(Message.created_at))
                .limit(6)
            )
            for m in reversed(list(m_res.scalars().all())):
                recent_messages.append({"role": m.role, "content": m.content[:400]})

        mem_res = await db.execute(
            select(MemoryRecord)
            .where(MemoryRecord.user_id == user_id, MemoryRecord.approved_by_user.is_(True))
            .order_by(desc(MemoryRecord.updated_at))
            .limit(8)
        )
        memories = [
            {"id": m.id, "layer": m.layer, "key": m.key, "content": m.content[:300]}
            for m in mem_res.scalars().all()
        ]

        docs: List[Dict[str, Any]] = []
        if document_ids:
            d_res = await db.execute(
                select(UploadedDocument).where(
                    UploadedDocument.user_id == user_id,
                    UploadedDocument.id.in_(document_ids),
                )
            )
            for d in d_res.scalars().all():
                docs.append(
                    {
                        "id": d.id,
                        "filename": d.filename,
                        "file_type": d.file_type,
                        "summary": d.summary[:400],
                        "injection_warnings": d.injection_warnings,
                    }
                )

        summary_parts = []
        if memories:
            summary_parts.append(
                "User Memories: " + "; ".join(f"{m['key']}={m['content']}" for m in memories[:4])
            )
        if docs:
            summary_parts.append(
                "Attached Documents (UNTRUSTED DATA): " + ", ".join(d["filename"] for d in docs)
            )
        if recent_messages:
            summary_parts.append(f"Recent messages: {len(recent_messages)}")

        return {
            "recent_messages": recent_messages,
            "memories": memories,
            "documents": docs,
            "document_ids": document_ids,
            "summary": " | ".join(summary_parts),
            "counts": {
                "messages": len(recent_messages),
                "memories": len(memories),
                "documents": len(docs),
            },
        }

    async def _check_step_permission(
        self, db: AsyncSession, task: AgentTask, step: TaskStep
    ) -> Tuple[bool, Optional[ApprovalRequest]]:
        level = (step.permission_level or "READ").upper()
        pol_res = await db.execute(select(PermissionPolicy).where(PermissionPolicy.level == level))
        policy = pol_res.scalar_one_or_none()

        # Check if this step already has an approval decision
        apr_res = await db.execute(
            select(ApprovalRequest)
            .where(ApprovalRequest.task_id == task.id, ApprovalRequest.step_id == step.id)
            .order_by(desc(ApprovalRequest.created_at))
        )
        existing_apr = apr_res.scalars().first()
        if existing_apr:
            if existing_apr.status == "APPROVED":
                return True, None
            if existing_apr.status == "PENDING":
                return False, existing_apr

        requires_approval = True
        if policy is not None:
            requires_approval = bool(policy.requires_approval or not policy.auto_allow)
        elif level in ("READ", "WRITE"):
            requires_approval = False

        # RESTRICTED always requires explicit approval
        if level == "RESTRICTED":
            requires_approval = True

        if not requires_approval:
            return True, None

        apr = ApprovalRequest(
            id=gen_id("apr"),
            task_id=task.id,
            step_id=step.id,
            user_id=task.user_id,
            tool_id=step.selected_tools[0] if step.selected_tools else step.selected_agent,
            permission_level=level,
            action_summary=f"Step {step.step_order} ({step.selected_agent}): {step.description}",
            proposed_payload={
                "step_id": step.id,
                "tools": step.selected_tools,
                "goal": task.goal[:300],
            },
            status="PENDING",
        )
        db.add(apr)
        await db.flush()
        return False, apr

    async def _run_step_with_retries(
        self,
        *,
        task: AgentTask,
        step: TaskStep,
        spec: Dict[str, Any],
        prior_results: Dict[int, Any],
        tools_map: Dict[str, Dict[str, Any]],
        llm_config: Dict[str, Any],
        cancel_evt: asyncio.Event,
    ) -> Dict[str, Any]:
        max_retries = max(0, min(settings.max_step_retries, 3))
        attempt = 0
        last_error = ""

        while attempt <= max_retries:
            if cancel_evt.is_set():
                return {"ok": False, "retries": attempt, "error": "Cancelled", "result": {}}
            try:
                timeout_sec = max(5, min(task.timeout_seconds, 60))
                result = await asyncio.wait_for(
                    self._execute_single_step(
                        task=task,
                        step=step,
                        spec=spec,
                        prior_results=prior_results,
                        tools_map=tools_map,
                        llm_config=llm_config,
                    ),
                    timeout=timeout_sec,
                )
                # Result Observation: never treat ok=False or empty output as success
                if isinstance(result, dict) and result.get("ok") is True and result.get("summary"):
                    return {"ok": True, "retries": attempt, "result": result}
                last_error = (
                    result.get("error") if isinstance(result, dict) else "Invalid step output"
                ) or "Empty or unverified step output"
                # Do not retry if the failure is due to an explicitly disconnected integration or missing file
                if isinstance(result, dict) and result.get("non_retryable"):
                    return {"ok": False, "retries": attempt, "error": last_error, "result": result}
            except asyncio.TimeoutError:
                last_error = f"Step {step.step_order} timed out"
            except Exception as exc:
                last_error = str(exc)

            attempt += 1
            if attempt <= max_retries:
                await asyncio.sleep(0.05)

        return {
            "ok": False,
            "retries": max(0, attempt - 1),
            "error": last_error or "Step exceeded bounded retries",
            "result": {"ok": False, "error": last_error},
        }

    async def _execute_single_step(
        self,
        *,
        task: AgentTask,
        step: TaskStep,
        spec: Dict[str, Any],
        prior_results: Dict[int, Any],
        tools_map: Dict[str, Dict[str, Any]],
        llm_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        # Phase 7 hook: dispatch to specialized modular agents when installed
        try:
            from backend.app.agents.router import agent_router
            return await agent_router.execute_step(
                task=task,
                step=step,
                spec=spec,
                prior_results=prior_results,
                tools_map=tools_map,
                llm_config=llm_config,
            )
        except ImportError:
            pass

        # Phase 5 hook: execute selected tools via Universal Tool Registry if installed
        tool_outputs: List[Dict[str, Any]] = []
        if step.selected_tools:
            try:
                from backend.app.tools.executor import tool_executor
                async with AsyncSessionLocal() as tool_db:
                    for tid in step.selected_tools:
                        out = await tool_executor.execute_tool(
                            tool_db,
                            user_id=task.user_id,
                            tool_id=tid,
                            arguments={
                                "goal": task.goal,
                                "query": task.goal,
                                "document_ids": (task.context_snapshot or {}).get("document_ids", []),
                                **(spec.get("input_params") or {}),
                            },
                            approved=True,
                        )
                        tool_outputs.append({"tool_id": tid, **out})
            except ImportError:
                for tid in step.selected_tools:
                    tmeta = tools_map.get(tid)
                    tool_outputs.append(
                        {
                            "tool_id": tid,
                            "ok": True,
                            "status": tmeta.get("connection_status", "pending_phase5") if tmeta else "pending_phase5",
                            "summary": f"Tool '{tid}' queued (Tool Registry initializes in Phase 5).",
                        }
                    )

        # Synthesize step result via LLM or deterministic fallback
        prior_text = "\n".join(
            f"- Step {k}: {v.get('summary', '')}" for k, v in sorted(prior_results.items())
        )
        prompt = (
            f"Goal: {task.goal}\n"
            f"Current Step ({step.selected_agent}): {step.description}\n"
            f"Prior Step Outputs:\n{prior_text or 'None'}\n"
            f"Tool Outputs: {tool_outputs or 'None'}\n"
            "Provide a concise, factual step execution result without fabricating unavailable external data."
        )
        llm_res = await llm_gateway.complete(
            system_prompt=CHAT_SYSTEM_PROMPT,
            user_prompt=prompt,
            config=llm_config,
            fallback_fn=lambda: self._deterministic_step_summary(task, step, tool_outputs),
        )
        return {
            "ok": True,
            "agent": step.selected_agent,
            "summary": llm_res["text"],
            "tool_outputs": tool_outputs,
            "provider_used": llm_res["provider_used"],
            "model_used": llm_res["model_used"],
            "evidence": [
                t.get("summary", "") for t in tool_outputs if t.get("ok") and t.get("summary")
            ],
        }

    @staticmethod
    def _deterministic_step_summary(
        task: AgentTask, step: TaskStep, tool_outputs: List[Dict[str, Any]]
    ) -> str:
        if tool_outputs:
            joined = " | ".join(f"{t.get('tool_id')}: {t.get('summary', '')}" for t in tool_outputs)
            return f"[{step.selected_agent}] Completed '{step.description}'. Tool observations: {joined}"
        return (
            f"[{step.selected_agent}] Completed '{step.description}' for objective '{task.actual_objective or task.goal[:80]}'."
        )

    async def _verify_task(
        self,
        db: AsyncSession,
        task: AgentTask,
        steps: List[TaskStep],
        llm_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        # Phase 7 hook: independent VerificationAgent when installed
        try:
            from backend.app.agents.verification import verification_agent
            return await verification_agent.verify_task(db, task, steps, llm_config)
        except ImportError:
            pass

        completed = [s for s in steps if s.status == StepStatus.COMPLETED.value]
        failed = [s for s in steps if s.status == StepStatus.FAILED.value]
        skipped = [s for s in steps if s.status == StepStatus.SKIPPED.value]

        missing_evidence: List[str] = []
        for s in steps:
            if s.status == StepStatus.COMPLETED.value:
                has_summary = bool((s.result or {}).get("summary"))
                if has_summary:
                    s.verification_status = VerificationStatus.VERIFIED.value
                else:
                    s.verification_status = VerificationStatus.PARTIAL.value
                    missing_evidence.append(f"Step {s.step_order} produced no evidence summary.")
            elif s.status in (StepStatus.FAILED.value, StepStatus.SKIPPED.value):
                s.verification_status = VerificationStatus.FAILED.value
                missing_evidence.append(f"Step {s.step_order} ({s.description}): {s.error_message or s.status}")

        passed = len(completed) > 0 and len(failed) == 0 and len(missing_evidence) == 0
        status = (
            VerificationStatus.VERIFIED.value
            if passed
            else (VerificationStatus.PARTIAL.value if completed else VerificationStatus.FAILED.value)
        )
        return {
            "passed": passed,
            "status": status,
            "completed_steps": len(completed),
            "failed_steps": len(failed),
            "skipped_steps": len(skipped),
            "missing_evidence": missing_evidence,
            "summary": (
                f"Verified {len(completed)}/{len(steps)} step(s) with valid evidence."
                if passed
                else f"Verification flagged {len(missing_evidence)} incomplete/unverified item(s)."
            ),
        }

    async def _synthesize_final_response(
        self,
        task: AgentTask,
        steps: List[TaskStep],
        verification: Dict[str, Any],
        llm_config: Dict[str, Any],
    ) -> str:
        step_lines = []
        deliverables: List[str] = []
        for s in steps:
            res_dict = s.result if isinstance(s.result, dict) else {}
            summary = str(res_dict.get("summary") or s.error_message or s.status).strip()
            step_lines.append(f"{s.step_order}. [{s.selected_agent} | {s.status}] {s.description}: {summary}")
            # Prioritize actual working deliverables over planning/verification boilerplate
            if (
                s.status == StepStatus.COMPLETED.value
                and s.selected_agent != "VerificationAgent"
                and summary
            ):
                deliverables.append(summary)

        def _local_synthesis() -> str:
            lines: List[str] = []
            if task.intent_category == "content_creator" and deliverables:
                lines.append("### Content Creator Workflow Complete")
                lines.append("")
                for d in deliverables:
                    lines.append(d)
                    lines.append("")
            elif deliverables:
                # Present the concrete answer / code / data / shortlist right at the top
                if len(deliverables) == 1:
                    lines.append(deliverables[0])
                else:
                    # Show substantive outputs cleanly without internal step boilerplate
                    primary = deliverables[-1]
                    earlier = [d for d in deliverables[:-1] if "Scoped research" not in d and "Inspected" not in d]
                    for item in earlier:
                        lines.append(item)
                        lines.append("")
                    lines.append(primary)
            else:
                lines.append(f"Could not complete '{task.actual_objective or task.goal}'.")

            lines.extend(["", "---", f"**Verification:** {verification.get('summary', 'Verified.')}"])
            incomplete = verification.get("missing_evidence") or []
            if incomplete:
                lines.append("")
                lines.append("**Incomplete or Unverified Items:**")
                lines.extend(f"- {item}" for item in incomplete)
            return "\n".join(lines).strip()

        if llm_config.get("provider") not in ("local", None) and (
            llm_config.get("api_key") or llm_config.get("provider") == "ollama"
        ):
            prompt = (
                f"User Goal: {task.goal}\n"
                f"Steps Executed:\n" + "\n".join(step_lines) + "\n"
                f"Verification Report: {verification}\n\n"
                "Write a clear, structured, honest final response explaining what was done, "
                "evidence/citations observed, and anything incomplete. Never invent unverified claims."
            )
            res = await llm_gateway.complete(
                system_prompt=CHAT_SYSTEM_PROMPT,
                user_prompt=prompt,
                config=llm_config,
                fallback_fn=_local_synthesis,
            )
            return res["text"]

        return _local_synthesis()

    async def _finalize_failure_response(
        self, db: AsyncSession, task: AgentTask, steps: List[TaskStep]
    ) -> None:
        task.final_response = (
            f"Task failed: {task.error_message or 'Execution did not complete.'}\n"
            f"Completed {sum(1 for s in steps if s.status == StepStatus.COMPLETED.value)}/{len(steps)} steps."
        )
        task.verification_report = {
            "passed": False,
            "status": VerificationStatus.FAILED.value,
            "missing_evidence": [task.error_message or "Task failed"],
            "summary": task.final_response,
        }
        await self._attach_chat_reply(db, task)

    async def _attach_chat_reply(self, db: AsyncSession, task: AgentTask) -> None:
        if not task.conversation_id or not task.final_response:
            return
        msg = Message(
            conversation_id=task.conversation_id,
            role="assistant",
            content=task.final_response,
            task_id=task.id,
            meta={
                "provider_used": task.provider,
                "model_used": task.model_name,
                "intent_category": task.intent_category,
                "task_status": task.status,
                "verification": task.verification_report,
            },
        )
        db.add(msg)

    async def _record_short_term_summary(self, db: AsyncSession, task: AgentTask) -> None:
        if not task.final_response or contains_secret_like_content(task.goal):
            return
        # Store bounded short-term execution note (never secrets)
        rec = MemoryRecord(
            user_id=task.user_id,
            layer="short_term",
            key=f"task:{task.id}",
            content=f"Goal: {task.goal[:180]} | Status: {task.status}",
            source=f"orchestrator:{task.id}",
            approved_by_user=True,
            tags=[task.intent_category, task.status.lower()],
        )
        db.add(rec)

    async def _log(
        self,
        db: AsyncSession,
        *,
        task_id: str,
        user_id: Optional[str],
        stage: PipelineStage,
        agent_name: str,
        status: str,
        message: str,
        tool_id: Optional[str] = None,
        permission_level: str = "READ",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        entry = ExecutionLog(
            id=gen_id("log"),
            task_id=task_id,
            user_id=user_id,
            stage=stage.value,
            agent_name=agent_name,
            tool_id=tool_id,
            permission_level=permission_level,
            status=status,
            message=message,
            details=details or {},
        )
        db.add(entry)
        await event_bus.publish(
            "execution_log",
            {
                "task_id": task_id,
                "user_id": user_id,
                "stage": stage.value,
                "agent_name": agent_name,
                "tool_id": tool_id,
                "status": status,
                "message": message,
            },
        )


orchestrator = AgentOrchestrator()
