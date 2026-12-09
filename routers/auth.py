"""Authentication: login with unit code + PIN, PIN change, current user."""

import logging
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import create_access_token, hash_pin, is_weak_pin, verify_pin
from config import get_settings
from database import get_session
from models import Cell, Fellowship, SeniorCell, User, Zone
from schemas import ChangePinRequest, LoginRequest, LoginResponse, UserResponse
from utils.helpers import as_aware, is_locked, utcnow
from utils.rate_limit import SlidingWindowLimiter
from utils.security import get_authenticated_user

logger = logging.getLogger(__name__)

router = APIRouter()

_settings = get_settings()
login_ip_limiter = SlidingWindowLimiter(
    _settings.login_ip_max_attempts, _settings.login_ip_window_seconds
)

# Verified against when a code matches no user, so unknown codes take as long
# as wrong PINs and response timing doesn't reveal which codes exist.
_DUMMY_HASH = hash_pin("000000")

INVALID_CREDENTIALS = "Invalid login code or PIN"


# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

async def _first_active_user(session: AsyncSession, *conditions) -> Optional[User]:
    result = await session.execute(
        select(User)
        .where(User.is_active.is_(True), *conditions)
        .order_by(User.created_at)
        .limit(1)
    )
    return result.scalars().first()


async def resolve_user_by_code(session: AsyncSession, code: str) -> Optional[User]:
    """Find the user a login code belongs to.

    A code is either set on the user directly, or on a unit, in which case it
    resolves to that unit's leader. Matching ignores case.
    """
    code = code.strip().upper()

    user = await _first_active_user(session, func.upper(User.login_code) == code)
    if user:
        return user

    unit_lookups = [
        (Cell, User.cell_id, ["cell_leader"]),
        (SeniorCell, User.senior_cell_id, ["senior_cell_leader"]),
        (Fellowship, User.fellowship_id, ["fellowship_pastor"]),
        (Zone, User.zone_id, ["zonal_admin", "zonal_pastor"]),
    ]
    for model, user_fk, roles in unit_lookups:
        res = await session.execute(
            select(model.id).where(func.upper(model.login_code) == code).limit(1)
        )
        unit_id = res.scalar_one_or_none()
        if unit_id is None:
            continue
        for role in roles:  # in order of preference
            user = await _first_active_user(session, user_fk == unit_id, User.role == role)
            if user:
                return user
        return None
    return None


async def build_user_response(session: AsyncSession, user: User) -> UserResponse:
    async def name_of(model, id_):
        if not id_:
            return None
        res = await session.execute(select(model.name).where(model.id == id_))
        return res.scalar_one_or_none()

    return UserResponse(
        id=str(user.id),
        phone=user.phone,
        code=user.login_code,
        name=user.name,
        role=user.role,
        cell_id=str(user.cell_id) if user.cell_id else None,
        senior_cell_id=str(user.senior_cell_id) if user.senior_cell_id else None,
        fellowship_id=str(user.fellowship_id) if user.fellowship_id else None,
        zone_id=str(user.zone_id) if user.zone_id else None,
        cell_name=await name_of(Cell, user.cell_id),
        senior_cell_name=await name_of(SeniorCell, user.senior_cell_id),
        fellowship_name=await name_of(Fellowship, user.fellowship_id),
        zone_name=await name_of(Zone, user.zone_id),
        email=user.email,
        photo_url=user.photo_url,
        is_active=bool(user.is_active),
        must_change_pin=bool(user.must_change_pin),
        preferred_locale=user.preferred_locale,
        preferred_currency=user.preferred_currency,
        created_at=user.created_at,
        last_login=user.last_login,
    )


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


async def _record_failed_attempt(session: AsyncSession, user: User) -> None:
    settings = get_settings()
    user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
    if user.failed_login_attempts >= settings.login_max_failed_attempts:
        user.locked_until = utcnow() + timedelta(minutes=settings.login_lockout_minutes)
        user.failed_login_attempts = 0
        logger.warning("Account locked after repeated failures: user_id=%s", user.id)
    await session.commit()


def _ensure_not_locked(user: User) -> None:
    if is_locked(user.locked_until):
        remaining = as_aware(user.locked_until) - utcnow()
        minutes = max(1, int(remaining.total_seconds() // 60) + 1)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed attempts. Try again in {minutes} minute(s).",
        )


# ═══════════════════════════════════════════════════════════════════════════════
# ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/auth/login", response_model=LoginResponse)
async def login(
    body: LoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """Log in with a unit login code and PIN. Returns a JWT and the user profile.

    If `user.must_change_pin` is true, the client must call
    `POST /api/auth/change-pin` before any other endpoint will accept the token.
    """
    ip = _client_key(request)
    if login_ip_limiter.is_limited(ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please wait a few minutes.",
        )

    user = await resolve_user_by_code(session, body.code)
    if not user:
        verify_pin(body.pin, _DUMMY_HASH)
        login_ip_limiter.hit(ip)
        logger.info("Login failed: unknown code")
        raise HTTPException(status_code=401, detail=INVALID_CREDENTIALS)

    _ensure_not_locked(user)

    if not verify_pin(body.pin, user.pin_hash):
        login_ip_limiter.hit(ip)
        await _record_failed_attempt(session, user)
        logger.info("Login failed: wrong PIN for user_id=%s", user.id)
        raise HTTPException(status_code=401, detail=INVALID_CREDENTIALS)

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login = utcnow()
    await session.commit()

    logger.info("Login success: user_id=%s role=%s", user.id, user.role)
    return LoginResponse(
        access_token=create_access_token(str(user.id), user.token_version or 0),
        user=await build_user_response(session, user),
    )


@router.post("/auth/change-pin", response_model=LoginResponse)
async def change_pin(
    body: ChangePinRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_authenticated_user),
):
    """Change the current user's PIN.

    Revokes every previously issued token and returns a fresh one.
    """
    _ensure_not_locked(user)

    if not verify_pin(body.current_pin, user.pin_hash):
        await _record_failed_attempt(session, user)
        raise HTTPException(status_code=400, detail="Current PIN is incorrect")
    if body.new_pin == body.current_pin:
        raise HTTPException(status_code=400, detail="New PIN must be different from the current PIN")
    if is_weak_pin(body.new_pin):
        raise HTTPException(
            status_code=400,
            detail="PIN is too easy to guess. Avoid repeated or sequential digits.",
        )

    user.pin_hash = hash_pin(body.new_pin)
    user.must_change_pin = False
    user.pin_changed_at = utcnow()
    user.failed_login_attempts = 0
    user.locked_until = None
    user.token_version = (user.token_version or 0) + 1
    await session.commit()

    logger.info("PIN changed: user_id=%s", user.id)
    return LoginResponse(
        access_token=create_access_token(str(user.id), user.token_version),
        user=await build_user_response(session, user),
    )


@router.get("/auth/me", response_model=UserResponse)
async def me(
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_authenticated_user),
):
    """Current user's profile. Available even before the PIN has been changed."""
    return await build_user_response(session, user)
