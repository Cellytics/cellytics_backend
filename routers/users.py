from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_session
from models import Cell, SeniorCell, User
from routers.auth import build_user_response
from schemas import ProfileUpdate, UserResponse
from utils.security import get_current_user

# Mounted under /api in main.py, so paths here start at /users.
router = APIRouter(prefix="/users", tags=["Users"])

# Must match LocaleConfig.supportedLanguages in the mobile app.
SUPPORTED_LOCALES = {"en", "fr", "es", "pt", "hi", "ar"}


class UserSettings(BaseModel):
    # BCP-47 language tag, e.g. "en" or "fr"; validated against SUPPORTED_LOCALES
    preferred_locale: Optional[str] = Field(None, max_length=10)
    # ISO 4217 currency code, e.g. "XAF", "USD"
    preferred_currency: Optional[str] = Field(None, pattern=r"^[A-Z]{3}$")


def _settings_of(user: User) -> dict:
    return {
        "preferred_locale": user.preferred_locale,
        "preferred_currency": user.preferred_currency,
    }


@router.get("/me/settings")
async def get_my_settings(current_user: User = Depends(get_current_user)):
    return _settings_of(current_user)


@router.put("/me/settings")
async def update_my_settings(
    payload: UserSettings,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    changes = payload.model_dump(exclude_unset=True)
    if "preferred_locale" in changes:
        locale = changes["preferred_locale"]
        if locale is not None:
            base = locale.split("-")[0].split("_")[0].lower()
            if base not in SUPPORTED_LOCALES:
                raise HTTPException(
                    status_code=422,
                    detail=f"Unsupported locale. Use one of: {', '.join(sorted(SUPPORTED_LOCALES))}",
                )
            locale = base
        current_user.preferred_locale = locale
    if "preferred_currency" in changes:
        current_user.preferred_currency = changes["preferred_currency"]

    await session.commit()
    return {"status": "ok", **_settings_of(current_user)}


@router.patch("/me", response_model=UserResponse)
async def update_my_profile(
    payload: ProfileUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Edit your own name, phone number, email and photo."""
    changes = payload.model_dump(exclude_unset=True)

    if "phone" in changes:
        phone = changes["phone"]
        if not phone:
            raise HTTPException(status_code=422, detail="Phone number cannot be empty")
        taken = await session.scalar(
            select(User.id).where(User.phone == phone, User.id != current_user.id)
        )
        if taken:
            raise HTTPException(status_code=409, detail="That phone number is used by another account")
        current_user.phone = phone

    if "name" in changes:
        name = (changes["name"] or "").strip()
        if not name:
            raise HTTPException(status_code=422, detail="Name cannot be empty")
        current_user.name = name
        # Units keep a copy of their leader's name for listings.
        for model in (Cell, SeniorCell):
            units = await session.execute(select(model).where(model.leader_id == current_user.id))
            for unit in units.scalars():
                unit.leader_name = name

    if "email" in changes:
        current_user.email = (changes["email"] or "").strip().lower() or None
    if "photo_url" in changes:
        current_user.photo_url = changes["photo_url"] or None

    await session.commit()
    return await build_user_response(session, current_user)
