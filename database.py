# database.py - Database connection and session management
#
# Schema changes are managed by Alembic (see alembic/). Do not alter tables
# from application code.

import ssl
from typing import AsyncGenerator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from config import get_settings

_LIBPQ_ONLY_PARAMS = {"sslmode", "channel_binding"}


def to_async_url(url: str) -> str:
    """Normalise a Postgres URL for asyncpg.

    Converts postgresql:// to postgresql+asyncpg:// and drops libpq-only query
    parameters (sslmode, channel_binding) that asyncpg rejects; TLS is
    configured through connect_args instead.
    """
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]
    parts = urlsplit(url)
    if not parts.query:
        return url
    query = [(k, v) for k, v in parse_qsl(parts.query) if k not in _LIBPQ_ONLY_PARAMS]
    return urlunsplit(parts._replace(query=urlencode(query)))


def _ssl_context(verify: bool) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if not verify:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _build_engine():
    settings = get_settings()
    connect_args: dict = {}
    if settings.db_ssl:
        connect_args["ssl"] = _ssl_context(settings.db_ssl_verify)
    return create_async_engine(
        to_async_url(settings.database_url),
        echo=False,
        # NullPool: Neon's pooler and Render's free tier both work best with
        # short-lived connections.
        poolclass=NullPool,
        connect_args=connect_args,
    )


engine = _build_engine()

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: one session per request."""
    async with AsyncSessionLocal() as session:
        yield session


async def close_db() -> None:
    await engine.dispose()
