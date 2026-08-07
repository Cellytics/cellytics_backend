from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database import get_session
from utils.security import get_current_user
from models import User

router = APIRouter(prefix="/api/users", tags=["Users"])


@router.get('/me/settings')
async def get_my_settings(current_user: User = Depends(get_current_user)):
    return {
        'preferred_locale': current_user.preferred_locale,
        'preferred_currency': current_user.preferred_currency,
    }


@router.put('/me/settings')
async def update_my_settings(
    payload: dict,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    try:
        # Re-load user in this session to ensure it is attached
        result = await session.execute(select(User).where(User.id == current_user.id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=404, detail='User not found')

        if 'preferred_locale' in payload:
            user.preferred_locale = payload.get('preferred_locale')
        if 'preferred_currency' in payload:
            user.preferred_currency = payload.get('preferred_currency')

        await session.commit()
        return {'status': 'ok'}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail='Failed to update settings')
