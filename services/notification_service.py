"""In-app notifications, with optional Firebase push.

Every notification is stored in the `notifications` table so the apps can show
it (GET /api/notifications). If FIREBASE_CREDENTIALS_JSON is configured and
firebase-admin is installed, a push is also attempted; `is_sent` records
whether the push actually went out.
"""

import json
import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from config import get_settings
from models import Notification, User
from utils.helpers import utcnow

logger = logging.getLogger(__name__)

_firebase_ready: Optional[bool] = None


def _init_firebase() -> bool:
    global _firebase_ready
    if _firebase_ready is not None:
        return _firebase_ready
    _firebase_ready = False
    creds_json = get_settings().firebase_credentials_json
    if not creds_json:
        return False
    try:
        import firebase_admin
        from firebase_admin import credentials

        if not firebase_admin._apps:
            firebase_admin.initialize_app(credentials.Certificate(json.loads(creds_json)))
        _firebase_ready = True
        logger.info("Firebase push enabled")
    except Exception:
        logger.exception("Firebase initialisation failed; push disabled")
    return _firebase_ready


def _send_push_sync(token: str, title: str, body: str, data: dict) -> Optional[str]:
    from firebase_admin import messaging

    message = messaging.Message(
        notification=messaging.Notification(title=title, body=body),
        data={k: str(v) for k, v in data.items()},
        token=token,
        android=messaging.AndroidConfig(priority="high"),
    )
    return messaging.send(message)


async def notify_user(
    session: AsyncSession,
    user: User,
    message: str,
    notification_type: str,
    title: str = "Cellytics",
    data: Optional[dict] = None,
) -> Notification:
    """Store a notification for `user` and try to push it. Commits.

    `data` travels with the push so the app can open the right screen.
    """
    notification = Notification(
        user_id=user.id,
        message=message,
        type=notification_type,
        data=data or None,
        fcm_token=user.fcm_token,
        is_sent=False,
    )

    if user.fcm_token and _init_firebase():
        try:
            message_id = await run_in_threadpool(
                _send_push_sync, user.fcm_token, title, message,
                {"type": notification_type, **(data or {})},
            )
            notification.is_sent = True
            notification.sent_at = utcnow()
            notification.fcm_message_id = message_id
        except Exception:
            logger.exception("Push failed for user_id=%s", user.id)

    session.add(notification)
    await session.commit()
    return notification
