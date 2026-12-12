"""ZENITH Productivity Hub API: tasks, projects, reminders, study plans, meeting notes & daily summary."""
from datetime import datetime
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.auth import get_current_user
from backend.app.db.models import ProductivityItem, ToolConnection, User, gen_id, utcnow
from backend.app.db.session import get_db

router = APIRouter(prefix="/api/productivity", tags=["Productivity Hub"])


class ProductivityCreateRequest(BaseModel):
    item_type: str = Field(default="task", pattern="^(task|project|reminder|study_plan|meeting_note)$")
    title: str = Field(..., min_length=2, max_length=200)
    description: str = Field(default="", max_length=8000)
    status: str = Field(default="todo", pattern="^(todo|in_progress|done)$")
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")
    project_name: Optional[str] = None
    due_at: Optional[str] = None
    action_items: List[str] = Field(default_factory=list)


class ProductivityUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=8000)
    status: Optional[str] = Field(default=None, pattern="^(todo|in_progress|done)$")
    priority: Optional[str] = Field(default=None, pattern="^(low|medium|high)$")
    project_name: Optional[str] = None
    due_at: Optional[str] = None
    action_items: Optional[List[str]] = None


class MeetingExtractRequest(BaseModel):
    title: str = Field(default="Meeting Notes", min_length=2, max_length=200)
    transcript: str = Field(..., min_length=10, max_length=20000)
    create_tasks: bool = True
    project_name: Optional[str] = None


def _parse_iso(raw: Optional[str]) -> Optional[datetime]:
    if not raw or not raw.strip():
        return None
    try:
        return datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def _serialize_item(item: ProductivityItem) -> Dict[str, Any]:
    return {
        "id": item.id,
        "item_type": item.item_type,
        "title": item.title,
        "description": item.description,
        "status": item.status,
        "priority": item.priority,
        "project_name": item.project_name,
        "due_at": item.due_at.isoformat() if item.due_at else None,
        "action_items": item.action_items or [],
        "metadata": item.metadata_json or {},
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


def _extract_action_items(text: str) -> List[str]:
    extracted: List[str] = []
    for line in text.splitlines():
        clean = line.strip().lstrip("-*• ").strip()
        if not clean:
            continue
        if re.match(r"^(todo|action|task|follow[- ]?up|next step)\s*[:\-]", clean, re.I) or any(
            kw in clean.lower() for kw in ("will ", "need to ", "must ", "deadline", "by friday", "by tomorrow")
        ):
            extracted.append(clean[:200])
    if not extracted:
        for sent in re.split(r"[.!?]\s+", text.strip()):
            s = sent.strip()
            if len(s) >= 12:
                extracted.append(s[:180])
            if len(extracted) >= 4:
                break
    return extracted[:12]


@router.get("/items")
async def list_items(
    item_type: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = select(ProductivityItem).where(ProductivityItem.user_id == current_user.id)
    if item_type:
        q = q.where(ProductivityItem.item_type == item_type)
    q = q.order_by(desc(ProductivityItem.updated_at))
    res = await db.execute(q)
    return {"items": [_serialize_item(it) for it in res.scalars().all()]}


@router.post("/items", status_code=201)
async def create_item(
    req: ProductivityCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    actions = req.action_items or (_extract_action_items(req.description) if req.item_type == "meeting_note" else [])
    item = ProductivityItem(
        id=gen_id("prod"),
        user_id=current_user.id,
        item_type=req.item_type,
        title=req.title.strip(),
        description=req.description.strip(),
        status=req.status,
        priority=req.priority,
        project_name=req.project_name.strip() if req.project_name else None,
        due_at=_parse_iso(req.due_at),
        action_items=actions,
        metadata_json={},
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return _serialize_item(item)


@router.put("/items/{item_id}")
async def update_item(
    item_id: str,
    req: ProductivityUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ProductivityItem).where(
            ProductivityItem.id == item_id,
            ProductivityItem.user_id == current_user.id,
        )
    )
    item = res.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Productivity item not found")
    if req.title is not None:
        item.title = req.title.strip()
    if req.description is not None:
        item.description = req.description.strip()
    if req.status is not None:
        item.status = req.status
    if req.priority is not None:
        item.priority = req.priority
    if req.project_name is not None:
        item.project_name = req.project_name.strip() or None
    if req.due_at is not None:
        item.due_at = _parse_iso(req.due_at)
    if req.action_items is not None:
        item.action_items = req.action_items
    item.updated_at = utcnow()
    await db.commit()
    await db.refresh(item)
    return _serialize_item(item)


@router.delete("/items/{item_id}")
async def delete_item(
    item_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ProductivityItem).where(
            ProductivityItem.id == item_id,
            ProductivityItem.user_id == current_user.id,
        )
    )
    item = res.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Productivity item not found")
    await db.delete(item)
    await db.commit()
    return {"deleted": True, "id": item_id}


@router.post("/meeting-extract", status_code=201)
async def extract_meeting_actions(
    req: MeetingExtractRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    actions = _extract_action_items(req.transcript)
    summary_lines = [ln.strip() for ln in req.transcript.splitlines() if ln.strip()][:5]
    note = ProductivityItem(
        id=gen_id("prod"),
        user_id=current_user.id,
        item_type="meeting_note",
        title=req.title.strip(),
        description="\n".join(summary_lines),
        status="done",
        priority="medium",
        project_name=req.project_name,
        action_items=actions,
        metadata_json={"full_chars": len(req.transcript)},
    )
    db.add(note)
    created_tasks: List[Dict[str, Any]] = []
    if req.create_tasks:
        for act in actions[:6]:
            t = ProductivityItem(
                id=gen_id("prod"),
                user_id=current_user.id,
                item_type="task",
                title=act[:180],
                description=f"Extracted from meeting: {req.title.strip()}",
                status="todo",
                priority="medium",
                project_name=req.project_name,
                action_items=[],
                metadata_json={"source_meeting_id": note.id},
            )
            db.add(t)
            created_tasks.append({"id": t.id, "title": t.title})
    await db.commit()
    await db.refresh(note)
    return {
        "meeting_note": _serialize_item(note),
        "extracted_action_items": actions,
        "created_tasks": created_tasks,
    }


@router.get("/daily-summary")
async def get_daily_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(ProductivityItem).where(ProductivityItem.user_id == current_user.id)
    )
    items = list(res.scalars().all())
    cal_res = await db.execute(
        select(ToolConnection).where(ToolConnection.tool_id.in_(["google_calendar", "gmail_draft"]))
    )
    conn_status = {c.tool_id: c.status for c in cal_res.scalars().all()}

    return {
        "total_items": len(items),
        "todo_count": sum(1 for i in items if i.status == "todo"),
        "in_progress_count": sum(1 for i in items if i.status == "in_progress"),
        "done_count": sum(1 for i in items if i.status == "done"),
        "by_type": {
            t: sum(1 for i in items if i.item_type == t)
            for t in ("task", "project", "reminder", "study_plan", "meeting_note")
        },
        "integrations": {
            "google_calendar": conn_status.get("google_calendar", "disconnected"),
            "gmail_draft": conn_status.get("gmail_draft", "disconnected"),
        },
        "high_priority_open": [
            _serialize_item(i) for i in items if i.priority == "high" and i.status != "done"
        ][:8],
    }
