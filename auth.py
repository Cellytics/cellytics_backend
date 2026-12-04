# auth.py - PIN hashing, PIN policy and JWT handling

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from passlib.context import CryptContext

from config import get_settings

ALGORITHM = "HS256"
PIN_LENGTH = 6

# 12 rounds in every real environment; the test suite lowers it for speed.
_BCRYPT_ROUNDS = 4 if get_settings().environment.lower() == "test" else 12
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=_BCRYPT_ROUNDS)


# ═══════════════════════════════════════════════════════════════════════════════
# PINS
# ═══════════════════════════════════════════════════════════════════════════════

def hash_pin(pin: str) -> str:
    return pwd_context.hash(pin)


def verify_pin(pin: str, pin_hash: Optional[str]) -> bool:
    if not pin_hash:
        return False
    try:
        return pwd_context.verify(pin, pin_hash)
    except (ValueError, TypeError):
        # Malformed or unknown hash format
        return False


def is_weak_pin(pin: str) -> bool:
    """Reject PINs that are trivially guessable."""
    if len(set(pin)) == 1:  # 000000, 111111, ...
        return True
    digits = [int(c) for c in pin]
    steps = {b - a for a, b in zip(digits, digits[1:])}
    if steps in ({1}, {-1}):  # 123456, 654321, ...
        return True
    if pin[:3] == pin[3:] or pin[:2] * 3 == pin:  # 123123, 121212
        return True
    return False


def generate_pin() -> str:
    """Random 6-digit PIN that passes the weak-PIN policy."""
    while True:
        pin = f"{secrets.randbelow(10 ** PIN_LENGTH):0{PIN_LENGTH}d}"
        if not is_weak_pin(pin):
            return pin


# ═══════════════════════════════════════════════════════════════════════════════
# JWT
# ═══════════════════════════════════════════════════════════════════════════════
#
# Tokens carry the user's token_version ("ver"). Changing or resetting a PIN, or
# deactivating a user, bumps token_version, which invalidates every token issued
# before it.

def create_access_token(subject: str, token_version: int = 0,
                        expires_delta: Optional[timedelta] = None) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(hours=settings.access_token_expire_hours))
    payload = {"sub": str(subject), "ver": int(token_version), "iat": now, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    """Return the token payload, or None if it is invalid or expired."""
    try:
        payload = jwt.decode(token, get_settings().jwt_secret_key, algorithms=[ALGORITHM])
    except jwt.InvalidTokenError:
        return None
    if not payload.get("sub"):
        return None
    return payload
