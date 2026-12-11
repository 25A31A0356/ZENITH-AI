"""Permission policy and approval management endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.auth import get_current_user
from backend.app.db.models import ApprovalRequest, PermissionPolicy, User
from backend.app.db.session import get_db
from backend.app.schemas.api import PermissionPolicyUpdateRequest


router = APIRouter(prefix="/api/permissions", tags=["Permissions & Security"])


@router.get("")
async def list_permissions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(PermissionPolicy))
    policies = res.scalars().all()
    apr_res = await db.execute(
        select(ApprovalRequest)
        .where(ApprovalRequest.user_id == current_user.id)
        .order_by(desc(ApprovalRequest.created_at))
        .limit(50)
    )
    approvals = apr_res.scalars().all()
    return {
        "policies": [
            {
                "level": p.level,
                "auto_allow": p.auto_allow,
                "requires_approval": p.requires_approval,
                "description": p.description,
            }
            for p in policies
        ],
        "approvals": [
            {
                "id": a.id,
                "task_id": a.task_id,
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
        ],
    }


@router.put("/{level}")
async def update_permission_policy(
    level: str,
    req: PermissionPolicyUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    norm = level.upper()
    res = await db.execute(select(PermissionPolicy).where(PermissionPolicy.level == norm))
    pol = res.scalar_one_or_none()
    if not pol:
        raise HTTPException(status_code=404, detail=f"Unknown permission level '{level}'")

    # Safety guardrail: RESTRICTED must always require explicit user confirmation
    if norm == "RESTRICTED" and req.requires_approval is False:
        raise HTTPException(
            status_code=400,
            detail="RESTRICTED actions must always require explicit user confirmation.",
        )

    if req.auto_allow is not None:
        pol.auto_allow = req.auto_allow
    if req.requires_approval is not None:
        pol.requires_approval = req.requires_approval
    await db.commit()
    await db.refresh(pol)
    return {
        "level": pol.level,
        "auto_allow": pol.auto_allow,
        "requires_approval": pol.requires_approval,
        "description": pol.description,
    }
