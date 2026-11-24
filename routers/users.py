from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_session
from models import User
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
