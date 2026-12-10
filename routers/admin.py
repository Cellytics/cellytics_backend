# routers/admin.py - Organisation setup (zones -> fellowships -> senior cells ->
# cells), login codes, and user management.

import logging
import secrets
from datetime import time as time_type
from typing import Iterable, Optional, Tuple
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import exists, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from auth import generate_pin, hash_pin
from database import get_session
from models import Cell, CellReport, Fellowship, SeniorCell, User, Zone
from schemas import (
    CellCreate, CellResponse, CellUpdate,
    FellowshipCreate, FellowshipResponse, FellowshipUpdate,
    IssuedLeader, IssuedLogin, PinIssuedResponse,
    SeniorCellCreate, SeniorCellResponse, SeniorCellUpdate, StructureCreate,
    UserCreate, UserCreateResponse, UserUpdate,
    ZoneCreate, ZoneResponse, ZoneUpdate,
)
from services.system_service import build_system_overview
from utils.helpers import is_locked
from utils.security import (
    ensure_cell_access,
    ensure_fellowship_access,
    ensure_senior_cell_access,
    ensure_zone_access,
    get_current_user,
    require_fellowship_pastor_or_above,
    require_senior_cell_leader_or_above,
    require_system_admin,
    require_zonal_admin_or_above,
    scoped_cell_query,
    scoped_fellowship_query,
    scoped_senior_cell_query,
    scoped_zone_query,
)

logger = logging.getLogger(__name__)

router = APIRouter()


# ═══════════════════════════════════════════════════════════════════════════════
# LOGIN CODES
# ═══════════════════════════════════════════════════════════════════════════════
#
# Codes are short and random: a one-letter unit prefix plus 5 characters from
# an alphabet without look-alikes (no 0/O, 1/I/L). They are unique across all
# units and users, because login resolves a code against every table.

CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_PREFIX = {Zone: "Z", Fellowship: "F", SeniorCell: "S", Cell: "C"}
CODE_TABLES = (User, Zone, Fellowship, SeniorCell, Cell)


async def code_in_use(session: AsyncSession, code: str) -> bool:
    code = code.upper()
    for model in CODE_TABLES:
        if await session.scalar(select(exists().where(func.upper(model.login_code) == code))):
            return True
    return False


async def generate_login_code(session: AsyncSession, model) -> str:
    prefix = CODE_PREFIX[model]
    for _ in range(20):
        code = prefix + "".join(secrets.choice(CODE_ALPHABET) for _ in range(5))
        if not await code_in_use(session, code):
            return code
    raise HTTPException(status_code=500, detail="Could not generate a unique login code")


async def _detach_user_codes(session: AsyncSession, old_code: Optional[str]) -> None:
    """Older leader accounts copied their unit's code onto the user row. When a
    unit's code changes, clear those copies so the leader logs in with the new
    unit code (login falls back from user codes to unit codes)."""
    if not old_code:
        return
    result = await session.execute(select(User).where(User.login_code == old_code))
    for user in result.scalars():
        user.login_code = None


async def _set_new_code(session: AsyncSession, unit) -> str:
    old = unit.login_code
    unit.login_code = await generate_login_code(session, type(unit))
    await _detach_user_codes(session, old)
    return unit.login_code


async def _set_chosen_code(session: AsyncSession, owner, code: Optional[str]) -> None:
    """Give a unit or a user a login code chosen by the system admin.

    None clears a user's personal code (they then sign in with their unit's
    code); a unit must always keep one.
    """
    if code is None:
        if not isinstance(owner, User):
            raise HTTPException(status_code=422, detail="A unit must keep a login code")
        owner.login_code = None
        return
    if (owner.login_code or "").upper() == code:
        return
    if await code_in_use(session, code):
        raise HTTPException(status_code=409, detail=f"The code {code} is already in use")
    old = owner.login_code
    owner.login_code = code
    if not isinstance(owner, User):
        await _detach_user_codes(session, old)


async def _is_unit_code(session: AsyncSession, code: str) -> bool:
    for model in (Zone, Fellowship, SeniorCell, Cell):
        if await session.scalar(select(exists().where(func.upper(model.login_code) == code.upper()))):
            return True
    return False


# ═══════════════════════════════════════════════════════════════════════════════
# SHARED HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

async def _commit(session: AsyncSession, conflict_detail: str) -> None:
    """Commit, turning unique-constraint violations into a 409."""
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail=conflict_detail)


async def _get_or_404(session: AsyncSession, model, id_: UUID, label: str):
    obj = await session.get(model, id_)
    if not obj:
        raise HTTPException(status_code=404, detail=f"{label} not found")
    return obj


async def _phone_taken(session: AsyncSession, phone: str, exclude_id: Optional[UUID] = None) -> bool:
    conditions = [User.phone == phone]
    if exclude_id:
        conditions.append(User.id != exclude_id)
    return bool(await session.scalar(select(exists().where(*conditions))))


async def _create_leader(
    session: AsyncSession,
    *,
    phone: str,
    name: str,
    role: str,
    zone_id: Optional[UUID] = None,
    fellowship_id: Optional[UUID] = None,
    senior_cell_id: Optional[UUID] = None,
    cell_id: Optional[UUID] = None,
) -> Tuple[User, str]:
    if await _phone_taken(session, phone):
        raise HTTPException(status_code=409, detail=f"Phone number {phone} is already registered")
    pin = generate_pin()
    user = User(
        phone=phone,
        name=name,
        pin_hash=hash_pin(pin),
        must_change_pin=True,
        role=role,
        zone_id=zone_id,
        fellowship_id=fellowship_id,
        senior_cell_id=senior_cell_id,
        cell_id=cell_id,
        is_active=True,
    )
    session.add(user)
    await session.flush()
    return user, pin


def _issued(user: User, pin: str, code: Optional[str]) -> IssuedLeader:
    return IssuedLeader(user_id=str(user.id), name=user.name, phone=user.phone,
                        login_code=code, initial_pin=pin)


async def _user_names(session: AsyncSession, ids: Iterable[Optional[UUID]]) -> dict:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    result = await session.execute(select(User.id, User.name).where(User.id.in_(ids)))
    return dict(result.all())


def _clean(value: Optional[str]) -> Optional[str]:
    value = (value or "").strip()
    return value or None


# ── Serialisers ──────────────────────────────────────────────────────────────

def zone_out(z: Zone) -> ZoneResponse:
    return ZoneResponse(id=str(z.id), name=z.name, location=z.location,
                        description=z.description, login_code=z.login_code,
                        created_at=z.created_at)


def fellowship_out(f: Fellowship, pastor_name: Optional[str] = None,
                   leader: Optional[IssuedLeader] = None) -> FellowshipResponse:
    return FellowshipResponse(id=str(f.id), name=f.name, location=f.location,
                              zone_id=str(f.zone_id), login_code=f.login_code,
                              pastor_name=pastor_name, created_at=f.created_at, leader=leader)


def senior_cell_out(sc: SeniorCell, leader_user_name: Optional[str] = None,
                    leader: Optional[IssuedLeader] = None) -> SeniorCellResponse:
    return SeniorCellResponse(id=str(sc.id), name=sc.name, fellowship_id=str(sc.fellowship_id),
                              login_code=sc.login_code,
                              leader_name=leader_user_name or sc.leader_name,
                              created_at=sc.created_at, leader=leader)


def cell_out(c: Cell, leader_user_name: Optional[str] = None,
             leader: Optional[IssuedLeader] = None) -> CellResponse:
    return CellResponse(id=str(c.id), name=c.name, senior_cell_id=str(c.senior_cell_id),
                        default_meeting_day=c.default_meeting_day,
                        meeting_time=c.meeting_time.strftime("%H:%M") if c.meeting_time else None,
                        login_code=c.login_code, leader_name=leader_user_name or c.leader_name,
                        is_active=c.is_active is not False, created_at=c.created_at, leader=leader)


def _parse_time(value: Optional[str]) -> Optional[time_type]:
    if not value:
        return None
    hour, minute = (int(p) for p in value.split(":"))
    return time_type(hour, minute)


# ═══════════════════════════════════════════════════════════════════════════════
# ZONES
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/admin/zones", response_model=ZoneResponse)
async def create_zone(
    request: ZoneCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Create a zone. System admin only."""
    require_system_admin(current_user)
    zone = Zone(name=request.name.strip(), location=_clean(request.location),
                description=_clean(request.description))
    zone.login_code = await generate_login_code(session, Zone)
    session.add(zone)
    await _commit(session, "A zone with this name already exists")
    await session.refresh(zone)
    return zone_out(zone)


@router.get("/admin/zones")
async def list_zones(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    result = await session.execute(scoped_zone_query(select(Zone), current_user).order_by(Zone.name))
    return [zone_out(z) for z in result.scalars().all()]


@router.get("/admin/zones/{zone_id}", response_model=ZoneResponse)
async def get_zone(
    zone_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    zone = await _get_or_404(session, Zone, zone_id, "Zone")
    await ensure_zone_access(current_user, zone_id)
    return zone_out(zone)


@router.patch("/admin/zones/{zone_id}", response_model=ZoneResponse)
async def update_zone(
    zone_id: UUID,
    request: ZoneUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Update a zone. System admin only."""
    require_system_admin(current_user)
    zone = await _get_or_404(session, Zone, zone_id, "Zone")
    changes = request.model_dump(exclude_unset=True)
    if changes.get("name"):
        zone.name = changes["name"].strip()
    if "location" in changes:
        zone.location = _clean(changes["location"])
    if "description" in changes:
        zone.description = _clean(changes["description"])
    if "login_code" in changes:
        await _set_chosen_code(session, zone, changes["login_code"])
    await _commit(session, "A zone with this name already exists")
    await session.refresh(zone)
    return zone_out(zone)


@router.delete("/admin/zones/{zone_id}")
async def delete_zone(
    zone_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Delete an empty zone. System admin only."""
    require_system_admin(current_user)
    zone = await _get_or_404(session, Zone, zone_id, "Zone")
    if await session.scalar(select(exists().where(Fellowship.zone_id == zone_id))):
        raise HTTPException(status_code=409,
                            detail="This zone still has fellowships. Remove them first.")
    await session.delete(zone)
    await session.commit()
    return {"message": "Zone deleted"}


@router.patch("/admin/zones/{zone_id}/regenerate-code", response_model=ZoneResponse)
async def regenerate_zone_code(
    zone_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Issue a new login code for a zone. System admin only."""
    require_system_admin(current_user)
    zone = await _get_or_404(session, Zone, zone_id, "Zone")
    await _set_new_code(session, zone)
    await session.commit()
    return zone_out(zone)


# ═══════════════════════════════════════════════════════════════════════════════
# FELLOWSHIPS
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/admin/fellowships", response_model=FellowshipResponse)
async def create_fellowship(
    request: FellowshipCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Create a fellowship, optionally with its pastor. Zonal admin and above."""
    require_zonal_admin_or_above(current_user)
    await _get_or_404(session, Zone, request.zone_id, "Zone")
    await ensure_zone_access(current_user, request.zone_id)

    if request.login_code:
        if await code_in_use(session, request.login_code):
            raise HTTPException(status_code=409, detail="That login code is already in use")
        code = request.login_code
    else:
        code = await generate_login_code(session, Fellowship)

    fellowship = Fellowship(name=request.name.strip(), location=_clean(request.location),
                            zone_id=request.zone_id, login_code=code)
    session.add(fellowship)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A fellowship with this name already exists in this zone")

    issued = None
    if request.leader_phone:
        pastor, pin = await _create_leader(
            session, phone=request.leader_phone,
            name=_clean(request.leader_name) or f"Pastor - {fellowship.name}",
            role="fellowship_pastor", zone_id=fellowship.zone_id, fellowship_id=fellowship.id,
        )
        fellowship.pastor_id = pastor.id
        issued = _issued(pastor, pin, fellowship.login_code)

    await _commit(session, "A fellowship with this name already exists in this zone")
    await session.refresh(fellowship)
    return fellowship_out(fellowship, issued.name if issued else None, issued)


@router.get("/admin/fellowships")
async def list_fellowships(
    zone_id: Optional[UUID] = Query(None),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(Fellowship)
    if zone_id:
        await ensure_zone_access(current_user, zone_id)
        query = query.where(Fellowship.zone_id == zone_id)
    query = scoped_fellowship_query(query, current_user).order_by(Fellowship.name)
    fellowships = (await session.execute(query)).scalars().all()
    names = await _user_names(session, (f.pastor_id for f in fellowships))
    return [fellowship_out(f, names.get(f.pastor_id)) for f in fellowships]


@router.get("/admin/fellowships/{fellowship_id}", response_model=FellowshipResponse)
async def get_fellowship(
    fellowship_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    fellowship = await _get_or_404(session, Fellowship, fellowship_id, "Fellowship")
    await ensure_fellowship_access(session, current_user, fellowship_id)
    names = await _user_names(session, [fellowship.pastor_id])
    return fellowship_out(fellowship, names.get(fellowship.pastor_id))


@router.patch("/admin/fellowships/{fellowship_id}", response_model=FellowshipResponse)
async def update_fellowship(
    fellowship_id: UUID,
    request: FellowshipUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Update a fellowship. Zonal admin and above."""
    require_zonal_admin_or_above(current_user)
    fellowship = await _get_or_404(session, Fellowship, fellowship_id, "Fellowship")
    await ensure_fellowship_access(session, current_user, fellowship_id)

    changes = request.model_dump(exclude_unset=True)
    if changes.get("name"):
        fellowship.name = changes["name"].strip()
    if "location" in changes:
        fellowship.location = _clean(changes["location"])
    if changes.get("zone_id") and changes["zone_id"] != fellowship.zone_id:
        require_system_admin(current_user)
        await _get_or_404(session, Zone, changes["zone_id"], "Zone")
        fellowship.zone_id = changes["zone_id"]
        # Everyone placed in this fellowship moves with it.
        await session.execute(update(User).where(User.fellowship_id == fellowship.id)
                              .values(zone_id=fellowship.zone_id))
    if "login_code" in changes:
        require_system_admin(current_user)
        await _set_chosen_code(session, fellowship, changes["login_code"])
    await _commit(session, "A fellowship with this name already exists in this zone")
    await session.refresh(fellowship)
    names = await _user_names(session, [fellowship.pastor_id])
    return fellowship_out(fellowship, names.get(fellowship.pastor_id))


@router.delete("/admin/fellowships/{fellowship_id}")
async def delete_fellowship(
    fellowship_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Delete an empty fellowship. Zonal admin and above."""
    require_zonal_admin_or_above(current_user)
    fellowship = await _get_or_404(session, Fellowship, fellowship_id, "Fellowship")
    await ensure_fellowship_access(session, current_user, fellowship_id)
    if await session.scalar(select(exists().where(SeniorCell.fellowship_id == fellowship_id))):
        raise HTTPException(status_code=409,
                            detail="This fellowship still has senior cells. Remove them first.")
    await session.delete(fellowship)
    await session.commit()
    return {"message": "Fellowship deleted"}


@router.patch("/admin/fellowships/{fellowship_id}/regenerate-code", response_model=FellowshipResponse)
async def regenerate_fellowship_code(
    fellowship_id: UUID,
    cascade: bool = Query(False, description="Also issue new codes for its senior cells and cells"),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    require_zonal_admin_or_above(current_user)
    fellowship = await _get_or_404(session, Fellowship, fellowship_id, "Fellowship")
    await ensure_fellowship_access(session, current_user, fellowship_id)

    await _set_new_code(session, fellowship)
    if cascade:
        senior_cells = (await session.execute(
            select(SeniorCell).where(SeniorCell.fellowship_id == fellowship_id)
        )).scalars().all()
        for sc in senior_cells:
            await _set_new_code(session, sc)
        cells = (await session.execute(
            select(Cell).join(SeniorCell, Cell.senior_cell_id == SeniorCell.id)
            .where(SeniorCell.fellowship_id == fellowship_id)
        )).scalars().all()
        for c in cells:
            await _set_new_code(session, c)

    await session.commit()
    names = await _user_names(session, [fellowship.pastor_id])
    return fellowship_out(fellowship, names.get(fellowship.pastor_id))


# ═══════════════════════════════════════════════════════════════════════════════
# SENIOR CELLS
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/admin/senior-cells", response_model=SeniorCellResponse)
async def create_senior_cell(
    request: SeniorCellCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Create a senior cell, optionally with its leader. Fellowship pastor and above."""
    require_fellowship_pastor_or_above(current_user)
    fellowship = await _get_or_404(session, Fellowship, request.fellowship_id, "Fellowship")
    await ensure_fellowship_access(session, current_user, request.fellowship_id)

    senior_cell = SeniorCell(name=request.name.strip(), fellowship_id=fellowship.id,
                             leader_name=_clean(request.leader_name),
                             login_code=await generate_login_code(session, SeniorCell))
    session.add(senior_cell)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A senior cell with this name already exists in this fellowship")

    issued = None
    if request.leader_phone:
        leader, pin = await _create_leader(
            session, phone=request.leader_phone,
            name=_clean(request.leader_name) or f"Leader - {senior_cell.name}",
            role="senior_cell_leader", zone_id=fellowship.zone_id,
            fellowship_id=fellowship.id, senior_cell_id=senior_cell.id,
        )
        senior_cell.leader_id = leader.id
        issued = _issued(leader, pin, senior_cell.login_code)

    await _commit(session, "A senior cell with this name already exists in this fellowship")
    await session.refresh(senior_cell)
    return senior_cell_out(senior_cell, issued.name if issued else None, issued)


@router.get("/admin/senior-cells")
async def list_senior_cells(
    fellowship_id: Optional[UUID] = Query(None),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(SeniorCell)
    if fellowship_id:
        await ensure_fellowship_access(session, current_user, fellowship_id)
        query = query.where(SeniorCell.fellowship_id == fellowship_id)
    query = scoped_senior_cell_query(query, current_user).order_by(SeniorCell.name)
    senior_cells = (await session.execute(query)).scalars().all()
    names = await _user_names(session, (sc.leader_id for sc in senior_cells))
    return [senior_cell_out(sc, names.get(sc.leader_id)) for sc in senior_cells]


@router.get("/admin/senior-cells/{senior_cell_id}", response_model=SeniorCellResponse)
async def get_senior_cell(
    senior_cell_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    senior_cell = await _get_or_404(session, SeniorCell, senior_cell_id, "Senior cell")
    await ensure_senior_cell_access(session, current_user, senior_cell_id)
    names = await _user_names(session, [senior_cell.leader_id])
    return senior_cell_out(senior_cell, names.get(senior_cell.leader_id))


@router.patch("/admin/senior-cells/{senior_cell_id}", response_model=SeniorCellResponse)
async def update_senior_cell(
    senior_cell_id: UUID,
    request: SeniorCellUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    require_fellowship_pastor_or_above(current_user)
    senior_cell = await _get_or_404(session, SeniorCell, senior_cell_id, "Senior cell")
    await ensure_senior_cell_access(session, current_user, senior_cell_id)

    changes = request.model_dump(exclude_unset=True)
    if changes.get("name"):
        senior_cell.name = changes["name"].strip()
    if "leader_name" in changes:
        senior_cell.leader_name = _clean(changes["leader_name"])
    if changes.get("fellowship_id") and changes["fellowship_id"] != senior_cell.fellowship_id:
        require_system_admin(current_user)
        target = await _get_or_404(session, Fellowship, changes["fellowship_id"], "Fellowship")
        senior_cell.fellowship_id = target.id
        await session.execute(update(User).where(User.senior_cell_id == senior_cell.id)
                              .values(fellowship_id=target.id, zone_id=target.zone_id))
    if "login_code" in changes:
        require_system_admin(current_user)
        await _set_chosen_code(session, senior_cell, changes["login_code"])
    await _commit(session, "A senior cell with this name already exists in this fellowship")
    await session.refresh(senior_cell)
    names = await _user_names(session, [senior_cell.leader_id])
    return senior_cell_out(senior_cell, names.get(senior_cell.leader_id))


@router.delete("/admin/senior-cells/{senior_cell_id}")
async def delete_senior_cell(
    senior_cell_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Delete an empty senior cell. Fellowship pastor and above."""
    require_fellowship_pastor_or_above(current_user)
    senior_cell = await _get_or_404(session, SeniorCell, senior_cell_id, "Senior cell")
    await ensure_senior_cell_access(session, current_user, senior_cell_id)
    if await session.scalar(select(exists().where(Cell.senior_cell_id == senior_cell_id))):
        raise HTTPException(status_code=409,
                            detail="This senior cell still has cells. Remove them first.")
    await session.delete(senior_cell)
    await session.commit()
    return {"message": "Senior cell deleted"}


@router.patch("/admin/senior-cells/{senior_cell_id}/regenerate-code", response_model=SeniorCellResponse)
async def regenerate_senior_cell_code(
    senior_cell_id: UUID,
    cascade: bool = Query(False, description="Also issue new codes for its cells"),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    require_fellowship_pastor_or_above(current_user)
    senior_cell = await _get_or_404(session, SeniorCell, senior_cell_id, "Senior cell")
    await ensure_senior_cell_access(session, current_user, senior_cell_id)

    await _set_new_code(session, senior_cell)
    if cascade:
        cells = (await session.execute(
            select(Cell).where(Cell.senior_cell_id == senior_cell_id)
        )).scalars().all()
        for c in cells:
            await _set_new_code(session, c)

    await session.commit()
    names = await _user_names(session, [senior_cell.leader_id])
    return senior_cell_out(senior_cell, names.get(senior_cell.leader_id))


# ═══════════════════════════════════════════════════════════════════════════════
# CELLS
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/admin/cells", response_model=CellResponse)
async def create_cell(
    request: CellCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Create a cell, optionally with its leader. Senior cell leader and above."""
    require_senior_cell_leader_or_above(current_user)
    senior_cell = await _get_or_404(session, SeniorCell, request.senior_cell_id, "Senior cell")
    await ensure_senior_cell_access(session, current_user, request.senior_cell_id)
    fellowship = await session.get(Fellowship, senior_cell.fellowship_id)

    cell = Cell(
        name=request.name.strip(),
        senior_cell_id=senior_cell.id,
        default_meeting_day=request.default_meeting_day,
        meeting_time=_parse_time(request.meeting_time),
        leader_name=_clean(request.leader_name),
        is_active=True,
        login_code=await generate_login_code(session, Cell),
    )
    session.add(cell)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A cell with this name already exists in this senior cell")

    issued = None
    if request.leader_phone:
        leader, pin = await _create_leader(
            session, phone=request.leader_phone,
            name=_clean(request.leader_name) or f"Leader - {cell.name}",
            role="cell_leader", zone_id=fellowship.zone_id if fellowship else None,
            fellowship_id=senior_cell.fellowship_id, senior_cell_id=senior_cell.id, cell_id=cell.id,
        )
        cell.leader_id = leader.id
        issued = _issued(leader, pin, cell.login_code)

    await _commit(session, "A cell with this name already exists in this senior cell")
    await session.refresh(cell)
    return cell_out(cell, issued.name if issued else None, issued)


@router.get("/admin/cells")
async def list_cells(
    senior_cell_id: Optional[UUID] = Query(None),
    fellowship_id: Optional[UUID] = Query(None),
    include_inactive: bool = Query(False),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(Cell)
    if senior_cell_id:
        await ensure_senior_cell_access(session, current_user, senior_cell_id)
        query = query.where(Cell.senior_cell_id == senior_cell_id)
    if fellowship_id:
        await ensure_fellowship_access(session, current_user, fellowship_id)
        query = query.where(Cell.senior_cell_id.in_(
            select(SeniorCell.id).where(SeniorCell.fellowship_id == fellowship_id)
        ))
    if not include_inactive:
        query = query.where(Cell.is_active.isnot(False))
    query = scoped_cell_query(query, current_user).order_by(Cell.name)
    cells = (await session.execute(query)).scalars().all()
    names = await _user_names(session, (c.leader_id for c in cells))
    return [cell_out(c, names.get(c.leader_id)) for c in cells]


@router.get("/admin/cells/{cell_id}", response_model=CellResponse)
async def get_cell(
    cell_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    cell = await _get_or_404(session, Cell, cell_id, "Cell")
    await ensure_cell_access(session, current_user, cell_id)
    names = await _user_names(session, [cell.leader_id])
    return cell_out(cell, names.get(cell.leader_id))


@router.patch("/admin/cells/{cell_id}", response_model=CellResponse)
async def update_cell(
    cell_id: UUID,
    request: CellUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    require_senior_cell_leader_or_above(current_user)
    cell = await _get_or_404(session, Cell, cell_id, "Cell")
    await ensure_cell_access(session, current_user, cell_id)

    changes = request.model_dump(exclude_unset=True)
    if changes.get("name"):
        cell.name = changes["name"].strip()
    if changes.get("default_meeting_day"):
        cell.default_meeting_day = changes["default_meeting_day"]
    if "meeting_time" in changes:
        cell.meeting_time = _parse_time(changes["meeting_time"])
    if "leader_name" in changes:
        cell.leader_name = _clean(changes["leader_name"])
    if changes.get("is_active") is not None:
        cell.is_active = changes["is_active"]
    if changes.get("senior_cell_id") and changes["senior_cell_id"] != cell.senior_cell_id:
        require_system_admin(current_user)
        target = await _get_or_404(session, SeniorCell, changes["senior_cell_id"], "Senior cell")
        fellowship = await session.get(Fellowship, target.fellowship_id)
        cell.senior_cell_id = target.id
        await session.execute(update(User).where(User.cell_id == cell.id).values(
            senior_cell_id=target.id, fellowship_id=target.fellowship_id,
            zone_id=fellowship.zone_id if fellowship else None))
    if "login_code" in changes:
        require_system_admin(current_user)
        await _set_chosen_code(session, cell, changes["login_code"])
    await _commit(session, "A cell with this name already exists in this senior cell")
    await session.refresh(cell)
    names = await _user_names(session, [cell.leader_id])
    return cell_out(cell, names.get(cell.leader_id))


@router.delete("/admin/cells/{cell_id}")
async def delete_cell(
    cell_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Delete a cell. A cell with reports is deactivated instead, so its report
    history is kept. Senior cell leader and above."""
    require_senior_cell_leader_or_above(current_user)
    cell = await _get_or_404(session, Cell, cell_id, "Cell")
    await ensure_cell_access(session, current_user, cell_id)

    if await session.scalar(select(exists().where(CellReport.cell_id == cell_id))):
        cell.is_active = False
        await session.commit()
        return {"message": "Cell has report history, so it was deactivated instead of deleted",
                "deactivated": True}

    await session.delete(cell)
    await session.commit()
    return {"message": "Cell deleted", "deactivated": False}


@router.patch("/admin/cells/{cell_id}/regenerate-code", response_model=CellResponse)
async def regenerate_cell_code(
    cell_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    require_senior_cell_leader_or_above(current_user)
    cell = await _get_or_404(session, Cell, cell_id, "Cell")
    await ensure_cell_access(session, current_user, cell_id)
    await _set_new_code(session, cell)
    await session.commit()
    names = await _user_names(session, [cell.leader_id])
    return cell_out(cell, names.get(cell.leader_id))


# ═══════════════════════════════════════════════════════════════════════════════
# ONE-STEP SETUP
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/admin/structure", response_model=list[IssuedLogin])
async def create_structure(
    request: StructureCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Add senior cells and their cells to a fellowship in one step.

    Leaders given a phone number get an account and a one-time PIN. Returns
    every new unit's login details, for the admin to share. All or nothing:
    if anything fails (e.g. a phone number already in use), nothing is saved.

    Fellowship pastors and above can add senior cells. Senior cell leaders can
    add cells to their own senior cell (give its `id`).
    """
    require_senior_cell_leader_or_above(current_user)
    fellowship = await _get_or_404(session, Fellowship, request.fellowship_id, "Fellowship")
    if current_user.role != "senior_cell_leader":
        # Senior cell leaders are checked per senior cell below.
        await ensure_fellowship_access(session, current_user, fellowship.id)

    issued: list[IssuedLogin] = []
    phones: set = set()

    def check_phone(phone: Optional[str]) -> None:
        if phone and phone in phones:
            raise HTTPException(status_code=409, detail=f"Phone number {phone} is listed twice")
        if phone:
            phones.add(phone)

    for item in request.senior_cells:
        if item.id:
            senior_cell = await _get_or_404(session, SeniorCell, item.id, "Senior cell")
            if senior_cell.fellowship_id != fellowship.id:
                raise HTTPException(status_code=422, detail=f"{senior_cell.name} is not in {fellowship.name}")
            await ensure_senior_cell_access(session, current_user, senior_cell.id)
        else:
            require_fellowship_pastor_or_above(current_user)
            check_phone(item.leader_phone)
            senior_cell = SeniorCell(
                name=item.name.strip(), fellowship_id=fellowship.id,
                leader_name=_clean(item.leader_name),
                login_code=await generate_login_code(session, SeniorCell),
            )
            session.add(senior_cell)
            try:
                await session.flush()
            except IntegrityError:
                await session.rollback()
                raise HTTPException(status_code=409,
                                    detail=f"{fellowship.name} already has a senior cell called {item.name}")
            pin = None
            if item.leader_phone:
                leader, pin = await _create_leader(
                    session, phone=item.leader_phone,
                    name=_clean(item.leader_name) or f"Leader - {senior_cell.name}",
                    role="senior_cell_leader", zone_id=fellowship.zone_id,
                    fellowship_id=fellowship.id, senior_cell_id=senior_cell.id,
                )
                senior_cell.leader_id = leader.id
            issued.append(IssuedLogin(
                unit_type="senior_cell", unit_id=str(senior_cell.id), unit_name=senior_cell.name,
                parent_name=fellowship.name, login_code=senior_cell.login_code,
                leader_name=_clean(item.leader_name), leader_phone=item.leader_phone, initial_pin=pin,
            ))

        for c in item.cells:
            check_phone(c.leader_phone)
            cell = Cell(
                name=c.name.strip(), senior_cell_id=senior_cell.id,
                default_meeting_day=c.default_meeting_day, leader_name=_clean(c.leader_name),
                is_active=True, login_code=await generate_login_code(session, Cell),
            )
            session.add(cell)
            try:
                await session.flush()
            except IntegrityError:
                await session.rollback()
                raise HTTPException(status_code=409,
                                    detail=f"{senior_cell.name} already has a cell called {c.name}")
            pin = None
            if c.leader_phone:
                leader, pin = await _create_leader(
                    session, phone=c.leader_phone,
                    name=_clean(c.leader_name) or f"Leader - {cell.name}",
                    role="cell_leader", zone_id=fellowship.zone_id, fellowship_id=fellowship.id,
                    senior_cell_id=senior_cell.id, cell_id=cell.id,
                )
                cell.leader_id = leader.id
            issued.append(IssuedLogin(
                unit_type="cell", unit_id=str(cell.id), unit_name=cell.name,
                parent_name=senior_cell.name, login_code=cell.login_code,
                leader_name=_clean(c.leader_name), leader_phone=c.leader_phone, initial_pin=pin,
            ))

    await _commit(session, "Some of these names are already in use")
    logger.info("Structure created in fellowship %s by %s: %s units",
                fellowship.id, current_user.id, len(issued))
    return issued


# ═══════════════════════════════════════════════════════════════════════════════
# USERS
# ═══════════════════════════════════════════════════════════════════════════════

ROLE_RANK = {
    "cell_leader": 1,
    "senior_cell_leader": 2,
    "fellowship_pastor": 3,
    "zonal_pastor": 4,
    "zonal_admin": 4,
    "system_admin": 5,
}


def can_manage(actor: User, role: str, zone_id, fellowship_id, senior_cell_id) -> bool:
    """Whether `actor` may create/edit/reset a user with this role and placement.

    System admins manage everyone. Otherwise an actor manages only lower-ranked
    users inside their own unit: zonal admins their zone, fellowship pastors
    their fellowship, senior cell leaders their senior cell.
    """
    if actor.role == "system_admin":
        return True
    if ROLE_RANK.get(role, 99) >= ROLE_RANK.get(actor.role, 0):
        return False
    if actor.role == "zonal_admin":
        return actor.zone_id is not None and zone_id == actor.zone_id
    if actor.role == "fellowship_pastor":
        return actor.fellowship_id is not None and fellowship_id == actor.fellowship_id
    if actor.role == "senior_cell_leader":
        return actor.senior_cell_id is not None and senior_cell_id == actor.senior_cell_id
    return False


def _ensure_can_manage_user(actor: User, target: User) -> None:
    if not can_manage(actor, target.role, target.zone_id, target.fellowship_id, target.senior_cell_id):
        raise HTTPException(status_code=403, detail="You cannot manage this user")


async def _effective_codes(session: AsyncSession, users) -> dict:
    """The code each user logs in with: their own, else their unit's."""
    unit_codes = {}
    for model in (Cell, SeniorCell, Fellowship, Zone):
        rows = await session.execute(select(model.id, model.login_code))
        unit_codes.update(dict(rows.all()))
    role_unit = {
        "cell_leader": "cell_id", "senior_cell_leader": "senior_cell_id",
        "fellowship_pastor": "fellowship_id", "zonal_admin": "zone_id", "zonal_pastor": "zone_id",
    }
    out = {}
    for u in users:
        attr = role_unit.get(u.role)
        out[u.id] = u.login_code or (unit_codes.get(getattr(u, attr)) if attr else None)
    return out


def user_out(u: User, code: Optional[str] = None) -> dict:
    return {
        "id": str(u.id),
        "phone": u.phone,
        "name": u.name,
        "role": u.role,
        "login_code": code,
        "zone_id": str(u.zone_id) if u.zone_id else None,
        "fellowship_id": str(u.fellowship_id) if u.fellowship_id else None,
        "senior_cell_id": str(u.senior_cell_id) if u.senior_cell_id else None,
        "cell_id": str(u.cell_id) if u.cell_id else None,
        "is_active": bool(u.is_active),
        "must_change_pin": bool(u.must_change_pin),
        "is_locked": is_locked(u.locked_until),
        "last_login": u.last_login.isoformat() if u.last_login else None,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


async def _resolve_placement(session: AsyncSession, request: UserCreate) -> dict:
    """Derive the full unit chain for a new user from the unit their role needs."""
    return await _placement_for(session, request.role.value, request.zone_id, request.fellowship_id,
                                request.senior_cell_id, request.cell_id)


UNIT_FOR_ROLE = {
    "zonal_admin": "zone_id", "zonal_pastor": "zone_id", "fellowship_pastor": "fellowship_id",
    "senior_cell_leader": "senior_cell_id", "cell_leader": "cell_id",
}


async def _placement_for(session: AsyncSession, role: str, zone_id=None, fellowship_id=None,
                         senior_cell_id=None, cell_id=None) -> dict:
    given = {"zone_id": zone_id, "fellowship_id": fellowship_id,
             "senior_cell_id": senior_cell_id, "cell_id": cell_id}
    needed = UNIT_FOR_ROLE.get(role)
    if needed and not given[needed]:
        raise HTTPException(status_code=422, detail=f"Choose the {needed[:-3].replace('_', ' ')} for this role")

    placement = {"zone_id": None, "fellowship_id": None, "senior_cell_id": None, "cell_id": None}
    if role in {"zonal_admin", "zonal_pastor"}:
        await _get_or_404(session, Zone, zone_id, "Zone")
        placement["zone_id"] = zone_id
    elif role == "fellowship_pastor":
        f = await _get_or_404(session, Fellowship, fellowship_id, "Fellowship")
        placement.update(zone_id=f.zone_id, fellowship_id=f.id)
    elif role == "senior_cell_leader":
        sc = await _get_or_404(session, SeniorCell, senior_cell_id, "Senior cell")
        f = await session.get(Fellowship, sc.fellowship_id)
        placement.update(zone_id=f.zone_id if f else None, fellowship_id=sc.fellowship_id,
                         senior_cell_id=sc.id)
    elif role == "cell_leader":
        c = await _get_or_404(session, Cell, cell_id, "Cell")
        sc = await session.get(SeniorCell, c.senior_cell_id)
        f = await session.get(Fellowship, sc.fellowship_id) if sc else None
        placement.update(zone_id=f.zone_id if f else None,
                         fellowship_id=sc.fellowship_id if sc else None,
                         senior_cell_id=c.senior_cell_id, cell_id=c.id)
    return placement


async def _link_as_unit_leader(session: AsyncSession, user: User) -> None:
    """Record the user as their unit's leader if the unit has none yet."""
    target = {
        "cell_leader": (Cell, user.cell_id, "leader_id"),
        "senior_cell_leader": (SeniorCell, user.senior_cell_id, "leader_id"),
        "fellowship_pastor": (Fellowship, user.fellowship_id, "pastor_id"),
        "zonal_admin": (Zone, user.zone_id, "zonal_admin_id"),
        "zonal_pastor": (Zone, user.zone_id, "zonal_pastor_id"),
    }.get(user.role)
    if not target or not target[1]:
        return
    model, unit_id, attr = target
    unit = await session.get(model, unit_id)
    if unit and getattr(unit, attr) is None:
        setattr(unit, attr, user.id)


async def _unlink_as_unit_leader(session: AsyncSession, user: User) -> None:
    for model, attr in ((Cell, "leader_id"), (SeniorCell, "leader_id"), (Fellowship, "pastor_id"),
                        (Zone, "zonal_admin_id"), (Zone, "zonal_pastor_id")):
        rows = await session.execute(select(model).where(getattr(model, attr) == user.id))
        for unit in rows.scalars():
            setattr(unit, attr, None)


@router.post("/admin/users", response_model=UserCreateResponse)
async def create_user(
    request: UserCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Create a user with a random one-time PIN they must change at first login."""
    placement = await _resolve_placement(session, request)
    if not can_manage(current_user, request.role.value, placement["zone_id"],
                      placement["fellowship_id"], placement["senior_cell_id"]):
        raise HTTPException(status_code=403, detail="You cannot create this user")

    user, pin = await _create_leader(
        session, phone=request.phone, name=request.name.strip(), role=request.role.value, **placement
    )
    await _link_as_unit_leader(session, user)
    await _commit(session, "Phone number already registered")
    await session.refresh(user)
    code = (await _effective_codes(session, [user])).get(user.id)

    return UserCreateResponse(
        user_id=str(user.id),
        phone=user.phone,
        name=user.name,
        role=user.role,
        login_code=code,
        initial_pin=pin,
        message="User created. Share the login code and PIN privately; "
                "they will be asked to choose a new PIN at first login.",
    )


@router.get("/admin/users")
async def list_users(
    zone_id: Optional[UUID] = Query(None),
    role: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Users the caller can manage: everyone (system admin), their zone (zonal
    admin) or their fellowship (fellowship pastor)."""
    query = select(User)
    if current_user.role == "system_admin":
        if zone_id:
            query = query.where(User.zone_id == zone_id)
    elif current_user.role == "zonal_admin":
        if zone_id and zone_id != current_user.zone_id:
            raise HTTPException(status_code=403, detail="Can only list users in your zone")
        query = query.where(User.zone_id == current_user.zone_id)
    elif current_user.role == "fellowship_pastor":
        query = query.where(User.fellowship_id == current_user.fellowship_id)
    else:
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    if role:
        query = query.where(User.role == role)
    users = (await session.execute(query.order_by(User.name))).scalars().all()
    codes = await _effective_codes(session, users)
    return [user_out(u, codes.get(u.id)) for u in users]


@router.get("/admin/users/{user_id}")
async def get_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    user = await _get_or_404(session, User, user_id, "User")
    if user.id != current_user.id:
        _ensure_can_manage_user(current_user, user)
    codes = await _effective_codes(session, [user])
    return user_out(user, codes.get(user.id))


@router.patch("/admin/users/{user_id}")
async def update_user(
    user_id: UUID,
    request: UserUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Edit name/phone, (de)activate, move to another role or unit, or (system
    admin) set a personal login code."""
    user = await _get_or_404(session, User, user_id, "User")
    _ensure_can_manage_user(current_user, user)

    changes = request.model_dump(exclude_unset=True)
    if changes.get("name"):
        user.name = changes["name"].strip()
    if changes.get("phone") and changes["phone"] != user.phone:
        if await _phone_taken(session, changes["phone"], exclude_id=user.id):
            raise HTTPException(status_code=409, detail="Phone number already registered")
        user.phone = changes["phone"]
    moving = {"role", "zone_id", "fellowship_id", "senior_cell_id", "cell_id"} & changes.keys()
    if moving:
        role = changes["role"].value if changes.get("role") else user.role
        if "system_admin" in (role, user.role):
            raise HTTPException(status_code=400, detail="The super admin account cannot be moved")
        placement = await _placement_for(session, role, *(changes.get(k) or (getattr(user, k) if role == user.role else None)
                                                          for k in ("zone_id", "fellowship_id", "senior_cell_id", "cell_id")))
        if not can_manage(current_user, role, placement["zone_id"], placement["fellowship_id"],
                          placement["senior_cell_id"]):
            raise HTTPException(status_code=403, detail="You cannot move this user there")
        if role != user.role or any(getattr(user, k) != v for k, v in placement.items()):
            await _unlink_as_unit_leader(session, user)
            user.role = role
            for k, v in placement.items():
                setattr(user, k, v)
            # A code copied from the old unit would sign them into the wrong place.
            if user.login_code and await _is_unit_code(session, user.login_code):
                user.login_code = None
            if user.is_active:
                await _link_as_unit_leader(session, user)
            user.token_version = (user.token_version or 0) + 1  # their session carried the old role
    if "login_code" in changes:
        require_system_admin(current_user)
        await _set_chosen_code(session, user, changes["login_code"])
    if changes.get("is_active") is not None and changes["is_active"] != user.is_active:
        if user.id == current_user.id:
            raise HTTPException(status_code=400, detail="You cannot deactivate yourself")
        user.is_active = changes["is_active"]
        if not user.is_active:
            user.token_version = (user.token_version or 0) + 1
            await _unlink_as_unit_leader(session, user)
        else:
            await _link_as_unit_leader(session, user)

    await _commit(session, "Phone number already registered")
    await session.refresh(user)
    codes = await _effective_codes(session, [user])
    return {**user_out(user, codes.get(user.id)), "message": "User updated"}


@router.delete("/admin/users/{user_id}")
async def delete_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Deactivate a user (users are never hard-deleted; their reports remain)."""
    user = await _get_or_404(session, User, user_id, "User")
    _ensure_can_manage_user(current_user, user)
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot deactivate yourself")

    user.is_active = False
    user.token_version = (user.token_version or 0) + 1
    await _unlink_as_unit_leader(session, user)
    await session.commit()
    return {"message": "User deactivated"}


@router.post("/admin/users/{user_id}/unlock")
async def unlock_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Clear a lock from too many wrong PINs. The user keeps their PIN."""
    user = await _get_or_404(session, User, user_id, "User")
    _ensure_can_manage_user(current_user, user)
    user.failed_login_attempts = 0
    user.locked_until = None
    await session.commit()
    logger.info("Account unlocked: user_id=%s by=%s", user.id, current_user.id)
    return {"message": "Account unlocked"}


@router.get("/admin/system")
async def system_overview(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Health, adoption, this week's reporting and what needs attention,
    across every zone. Super admin only."""
    require_system_admin(current_user)
    return await build_system_overview(session)


@router.get("/admin/tree")
async def structure_tree(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Every zone, fellowship, senior cell and cell in one nested list, with
    login codes and who leads each. System admin only."""
    require_system_admin(current_user)
    zones = (await session.execute(select(Zone).order_by(Zone.name))).scalars().all()
    fellowships = (await session.execute(select(Fellowship).order_by(Fellowship.name))).scalars().all()
    seniors = (await session.execute(select(SeniorCell).order_by(SeniorCell.name))).scalars().all()
    cells = (await session.execute(select(Cell).order_by(Cell.name))).scalars().all()
    users = (await session.execute(select(User).where(User.is_active.is_not(False)))).scalars().all()

    by_id = {u.id: u for u in users}
    led = {}  # (role, unit id) -> leader names
    for u in users:
        attr = UNIT_FOR_ROLE.get(u.role)
        if attr and getattr(u, attr):
            led.setdefault((u.role, getattr(u, attr)), []).append(u.name)

    def leaders(role, unit_id, linked_id=None, fallback=None):
        names = list(led.get((role, unit_id), []))
        linked = by_id.get(linked_id)
        if linked and linked.name not in names:
            names.insert(0, linked.name)
        return names or ([fallback] if fallback else [])

    cells_by_sc, sc_by_f, f_by_z = {}, {}, {}
    for c in cells:
        cells_by_sc.setdefault(c.senior_cell_id, []).append({
            "id": str(c.id), "name": c.name, "login_code": c.login_code,
            "default_meeting_day": c.default_meeting_day,
            "meeting_time": c.meeting_time.strftime("%H:%M") if c.meeting_time else None,
            "is_active": c.is_active is not False,
            "leaders": leaders("cell_leader", c.id, c.leader_id, c.leader_name),
        })
    for sc in seniors:
        sc_by_f.setdefault(sc.fellowship_id, []).append({
            "id": str(sc.id), "name": sc.name, "login_code": sc.login_code,
            "leaders": leaders("senior_cell_leader", sc.id, sc.leader_id, sc.leader_name),
            "cells": cells_by_sc.get(sc.id, []),
        })
    for f in fellowships:
        f_by_z.setdefault(f.zone_id, []).append({
            "id": str(f.id), "name": f.name, "location": f.location, "login_code": f.login_code,
            "leaders": leaders("fellowship_pastor", f.id, f.pastor_id),
            "senior_cells": sc_by_f.get(f.id, []),
        })
    return [{
        "id": str(z.id), "name": z.name, "location": z.location, "description": z.description,
        "login_code": z.login_code,
        "admins": leaders("zonal_admin", z.id, z.zonal_admin_id),
        "pastors": leaders("zonal_pastor", z.id, z.zonal_pastor_id),
        "fellowships": f_by_z.get(z.id, []),
    } for z in zones]


@router.post("/admin/users/{user_id}/reset-pin", response_model=PinIssuedResponse)
async def reset_user_pin(
    user_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Issue a new random one-time PIN. Signs the user out everywhere and
    unlocks the account; they must choose a new PIN at next login."""
    user = await _get_or_404(session, User, user_id, "User")
    _ensure_can_manage_user(current_user, user)

    pin = generate_pin()
    user.pin_hash = hash_pin(pin)
    user.must_change_pin = True
    user.failed_login_attempts = 0
    user.locked_until = None
    user.token_version = (user.token_version or 0) + 1
    await session.commit()
    logger.info("PIN reset: user_id=%s by=%s", user.id, current_user.id)

    codes = await _effective_codes(session, [user])
    return PinIssuedResponse(
        user_id=str(user.id),
        name=user.name,
        login_code=codes.get(user.id),
        initial_pin=pin,
        message="PIN reset. Share it privately; the user must choose a new PIN at next login.",
    )
