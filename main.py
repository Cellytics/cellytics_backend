# main.py - Application entry point. Business logic lives in routers/ and services/.

import logging
from contextlib import asynccontextmanager

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from sqlalchemy import text

from config import get_settings
from database import AsyncSessionLocal, close_db
from routers import (
    admin, auth, dashboards, members, notifications, public, reports, uploads, users,
)
from services.reminder_service import send_report_reminders
from utils.helpers import REPORT_TZ, utcnow

settings = get_settings()

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("cellytics")


# ═══════════════════════════════════════════════════════════════════════════════
# SCHEDULED JOBS: keep-alive ping (Render free tier sleeps after ~15 min idle)
# and the daily report reminder.
# ═══════════════════════════════════════════════════════════════════════════════

scheduler = AsyncIOScheduler(timezone=REPORT_TZ)


async def remind_missing_reports() -> None:
    try:
        async with AsyncSessionLocal() as session:
            await send_report_reminders(session)
    except Exception:  # never let the scheduler die
        logger.exception("Report reminders failed")


def ping_keepalive() -> None:
    try:
        response = httpx.get(f"{settings.keepalive_url.rstrip('/')}/health", timeout=10)
        if response.status_code != 200:
            logger.warning("Keep-alive ping returned %s", response.status_code)
    except Exception as e:  # never let the scheduler thread die
        logger.warning("Keep-alive ping failed: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Cellytics API starting (environment=%s)", settings.environment)
    if settings.keepalive_url:
        scheduler.add_job(ping_keepalive, "interval", minutes=5, id="keep_alive_ping")
        logger.info("Keep-alive ping enabled for %s", settings.keepalive_url)
    if 0 <= settings.reminder_hour <= 23 and settings.environment != "test":
        scheduler.add_job(remind_missing_reports, "cron", day_of_week="tue-sat",
                          hour=settings.reminder_hour, id="report_reminders")
        logger.info("Daily report reminders at %02d:00 WAT, Tuesday to Saturday",
                    settings.reminder_hour)
    if scheduler.get_jobs() and not scheduler.running:
        scheduler.start()
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)
    await close_db()


app = FastAPI(
    title="Cellytics API",
    description="Cell reporting and dashboards for BLW cell ministry",
    version="1.1.0",
    lifespan=lifespan,
    # Interactive docs are handy in development but advertise the whole API.
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
    swagger_ui_parameters={"persistAuthorization": True},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex,
    # Auth uses a bearer header, not cookies, so credentials aren't needed.
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "Accept-Language"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if settings.is_production:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    # Log the full error server-side; never leak internals to clients.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title, version=app.version, description=app.description, routes=app.routes
    )
    schema.setdefault("components", {})["securitySchemes"] = {
        "BearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
    }
    schema["security"] = [{"BearerAuth": []}]
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi


# ═══════════════════════════════════════════════════════════════════════════════
# HEALTH
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/", tags=["Health"])
async def root():
    return {"message": "Cellytics API", "version": app.version, "status": "running"}


@app.get("/health", tags=["Health"])
async def health_check():
    """Liveness: the process is up. Cheap; used by the keep-alive ping."""
    return {"status": "ok", "timestamp": utcnow().isoformat()}


@app.get("/health/ready", tags=["Health"])
async def readiness_check():
    """Readiness: the database is reachable."""
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Readiness check failed")
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return {"status": "ok"}


# ═══════════════════════════════════════════════════════════════════════════════
# ROUTERS
# ═══════════════════════════════════════════════════════════════════════════════

app.include_router(public.router)  # /api/public/* — no auth
app.include_router(auth.router, prefix="/api", tags=["Auth"])
app.include_router(admin.router, prefix="/api", tags=["Admin"])
app.include_router(reports.router, prefix="/api", tags=["Reports"])
app.include_router(dashboards.router, prefix="/api", tags=["Dashboards"])
app.include_router(notifications.router, prefix="/api", tags=["Notifications"])
app.include_router(uploads.router, prefix="/api", tags=["Uploads"])
app.include_router(users.router, prefix="/api", tags=["Users"])
app.include_router(members.router, prefix="/api", tags=["Cell members"])
