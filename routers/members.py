"""Cell members: the people in each cell, kept up to date by its leader."""

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_session
from models import Cell, CellMember, User
from schemas import CellMemberCreate, CellMemberUpdate
from utils.security import ensure_cell_access, get_current_user, require_roles

router = APIRouter()

# Zonal pastors oversee but do not edit unit data elsewhere either.
EDIT_ROLES = {"cell_leader", "senior_cell_leader", "fellowship_pastor", "zonal_admin", "system_admin"}


def member_out(m: CellMember) -> dict:
    return {
        "id": str(m.id),
        "cell_id": str(m.cell_id),
        "name": m.name,
        "phone": m.phone,
        "joined_on": m.joined_on.isoformat() if m.joined_on else None,
        "is_active": bool(m.is_active),
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def _clean(value: Optional[str]) -> Optional[str]:
    value = (value or "").strip()
    return value or None


async def _cell_or_404(session: AsyncSession, user: User, cell_id: UUID) -> Cell:
    cell = await session.get(Cell, cell_id)
    if not cell:
        raise HTTPException(status_code=404, detail="Cell not found")
    await ensure_cell_access(session, user, cell_id)
    return cell


async def _member_or_404(session: AsyncSession, cell_id: UUID, member_id: UUID) -> CellMember:
    member = await session.get(CellMember, member_id)
    if not member or member.cell_id != cell_id:
        raise HTTPException(status_code=404, detail="Member not found")
    return member


@router.get("/cells/{cell_id}/members")
async def list_members(
    cell_id: UUID,
    include_inactive: bool = Query(False),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    await _cell_or_404(session, current_user, cell_id)
    query = select(CellMember).where(CellMember.cell_id == cell_id)
    if not include_inactive:
        query = query.where(CellMember.is_active.is_(True))
    members = (await session.execute(query.order_by(CellMember.name))).scalars().all()
    return {"count": len(members), "members": [member_out(m) for m in members]}


@router.post("/cells/{cell_id}/members", status_code=201)
async def add_member(
    cell_id: UUID,
    body: CellMemberCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    require_roles(current_user, EDIT_ROLES)
    await _cell_or_404(session, current_user, cell_id)
    name = _clean(body.name)
    if not name:
        raise HTTPException(status_code=422, detail="Name is required")
    member = CellMember(cell_id=cell_id, name=name, phone=_clean(body.phone),
                        joined_on=body.joined_on, is_active=True)
    session.add(member)
    await session.commit()
    await session.refresh(member)
    return member_out(member)


@router.patch("/cells/{cell_id}/members/{member_id}")
async def update_member(
    cell_id: UUID,
    member_id: UUID,
    body: CellMemberUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    require_roles(current_user, EDIT_ROLES)
    await _cell_or_404(session, current_user, cell_id)
    member = await _member_or_404(session, cell_id, member_id)
    changes = body.model_dump(exclude_unset=True)
    if "name" in changes:
        name = _clean(changes["name"])
        if not name:
            raise HTTPException(status_code=422, detail="Name is required")
        member.name = name
    if "phone" in changes:
        member.phone = _clean(changes["phone"])
    if "joined_on" in changes:
        member.joined_on = changes["joined_on"]
    if "is_active" in changes and changes["is_active"] is not None:
        member.is_active = changes["is_active"]
    await session.commit()
    return member_out(member)


@router.delete("/cells/{cell_id}/members/{member_id}")
async def remove_member(
    cell_id: UUID,
    member_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    require_roles(current_user, EDIT_ROLES)
    await _cell_or_404(session, current_user, cell_id)
    member = await _member_or_404(session, cell_id, member_id)
    await session.delete(member)
    await session.commit()
    return {"success": True}
