from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_session
from models import Cell, Notification, User
from services.notification_service import notify_user
from utils.security import ensure_cell_access, get_current_user, require_roles

router = APIRouter()

NUDGE_ROLES = {"senior_cell_leader", "fellowship_pastor", "zonal_admin", "system_admin"}


class FcmTokenRequest(BaseModel):
    fcm_token: str = Field(..., min_length=1, max_length=255)


class NudgeRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)


async def _save_fcm_token(token: str, session: AsyncSession, user: User) -> dict:
    user.fcm_token = token
    await session.commit()
    return {"success": True}


@router.post("/users/fcm-token")
@router.post("/notifications/fcm-token")
async def update_fcm_token(
    body: Optional[FcmTokenRequest] = Body(None),
    fcm_token: Optional[str] = Query(None, max_length=255),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Register the device's FCM token for push notifications.

    Accepts the token as a JSON body ({"fcm_token": ...}) or, for older app
    builds, as a query parameter. Served at both paths for compatibility.
    """
    token = body.fcm_token if body else fcm_token
    if not token:
        raise HTTPException(status_code=422, detail="fcm_token is required")
    return await _save_fcm_token(token, session, current_user)


@router.post("/notifications/send-nudge/{cell_id}")
async def send_nudge(
    cell_id: UUID,
    body: Optional[NudgeRequest] = Body(None),
    message: Optional[str] = Query(None, max_length=500),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Send a reminder to a cell's leader (FR-5: senior cell leader and above)."""
    require_roles(current_user, NUDGE_ROLES)
    text = (body.message if body else message or "").strip()
    if not text:
        raise HTTPException(status_code=422, detail="message is required")

    cell = await session.get(Cell, cell_id)
    if not cell:
        raise HTTPException(status_code=404, detail="Cell not found")
    await ensure_cell_access(session, current_user, cell_id)

    leader = await _find_cell_leader(session, cell)
    if not leader:
        raise HTTPException(status_code=400, detail="Cell has no active leader")

    notification = await notify_user(session, leader, text, "manual_nudge", title=cell.name)
    return {
        "success": True,
        "cell_name": cell.name,
        "leader_name": leader.name,
        "message": text,
        "pushed": notification.is_sent,
    }


async def _find_cell_leader(session: AsyncSession, cell: Cell) -> Optional[User]:
    if cell.leader_id:
        leader = await session.get(User, cell.leader_id)
        if leader and leader.is_active:
            return leader
    result = await session.execute(
        select(User)
        .where(User.cell_id == cell.id, User.role == "cell_leader", User.is_active.is_(True))
        .order_by(User.created_at)
        .limit(1)
    )
    return result.scalars().first()


@router.get("/notifications")
async def get_notifications(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """The current user's notifications, newest first, with the unread count."""
    result = await session.execute(
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(desc(Notification.created_at))
        .offset(offset)
        .limit(limit)
    )
    notifications = result.scalars().all()
    unread = await session.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
    )
    return {
        "count": len(notifications),
        "unread_count": unread or 0,
        "offset": offset,
        "limit": limit,
        "notifications": [
            {
                "id": str(n.id),
                "message": n.message,
                "type": n.type,
                "data": n.data or {},
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notifications
        ],
    }


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    result = await session.execute(
        update(Notification)
        .where(Notification.id == notification_id, Notification.user_id == current_user.id)
        .values(is_read=True)
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Notification not found")
    await session.commit()
    return {"success": True}


@router.post("/notifications/read-all")
async def mark_all_read(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    await session.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    await session.commit()
    return {"success": True}
