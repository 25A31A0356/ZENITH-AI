"""Lightweight built-in async workflow scheduler (requires no external Celery/Redis)."""
import asyncio
from datetime import timedelta, timezone
from typing import Optional
from sqlalchemy import select

from backend.app.db.models import Workflow, utcnow
from backend.app.db.session import AsyncSessionLocal
from backend.app.orchestrator.engine import orchestrator
from backend.app.workflows.executor import workflow_executor


class WorkflowScheduler:
    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self.run_due_workflows()
            except Exception:
                pass
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=30.0)
            except asyncio.TimeoutError:
                pass

    async def run_due_workflows(self) -> int:
        triggered = 0
        async with AsyncSessionLocal() as db:
            res = await db.execute(
                select(Workflow).where(
                    Workflow.trigger_type == "schedule",
                    Workflow.is_active.is_(True),
                )
            )
            now = utcnow()
            tools_map = await orchestrator._load_tools_map(db)
            for wf in res.scalars().all():
                interval = wf.schedule_interval_minutes or 1440
                last_run = wf.last_run_at
                if last_run and last_run.tzinfo is None:
                    last_run = last_run.replace(tzinfo=timezone.utc)
                due = last_run is None or (now - last_run) >= timedelta(minutes=interval)
                if due:
                    await workflow_executor.execute_workflow(
                        db,
                        workflow=wf,
                        user_id=wf.user_id,
                        trigger_source="schedule",
                        tools_map=tools_map,
                    )
                    triggered += 1
        return triggered


workflow_scheduler = WorkflowScheduler()
