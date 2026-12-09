# config.py - Central application settings, loaded from environment / .env
#
# Every setting the app reads lives here. Required secrets have no defaults, so
# a misconfigured deployment fails at startup instead of running insecurely.

from functools import lru_cache
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ── Runtime ──────────────────────────────────────────────────────────────
    environment: str = Field("development", description="development | production | test")
    log_level: str = "INFO"

    # ── Database ─────────────────────────────────────────────────────────────
    database_url: str
    # Verify the database server's TLS certificate. Neon has valid certificates,
    # so this should stay on; turn it off only for a local server without TLS.
    db_ssl: bool = True
    db_ssl_verify: bool = True

    # ── Auth ─────────────────────────────────────────────────────────────────
    jwt_secret_key: str = Field(..., min_length=32)
    access_token_expire_hours: int = 24 * 14
    # Users created or reset by an admin must choose their own PIN before
    # using anything else. Turn off only during a staged rollout of the apps.
    require_pin_change: bool = True
    # Account lockout after repeated wrong PINs
    login_max_failed_attempts: int = 5
    login_lockout_minutes: int = 15
    # Per-IP throttle on the login endpoint (in-process; one Render instance)
    login_ip_max_attempts: int = 30
    login_ip_window_seconds: int = 300

    # ── HTTP ─────────────────────────────────────────────────────────────────
    # Comma-separated list of allowed browser origins.
    cors_origins: str = "http://localhost:3000,http://localhost:3001"
    # Regex for extra allowed origins (e.g. this project's Vercel previews).
    cors_origin_regex: Optional[str] = None

    # Render free tier sleeps after inactivity. When set, the app pings this
    # URL every 5 minutes. Leave unset locally so dev servers don't ping prod.
    keepalive_url: Optional[str] = None

    # ── Photo storage ────────────────────────────────────────────────────────
    # Cloudflare R2 is used when all its values are set, else Appwrite, else
    # the database. Any photo the chosen storage refuses goes to the database.
    r2_account_id: Optional[str] = None
    r2_access_key_id: Optional[str] = None
    r2_secret_access_key: Optional[str] = None
    r2_bucket: Optional[str] = None
    # The bucket's public address, e.g. https://pub-xxxx.r2.dev
    r2_public_url: Optional[str] = None

    appwrite_endpoint: Optional[str] = None
    appwrite_project_id: Optional[str] = None
    appwrite_api_key: Optional[str] = None
    appwrite_bucket_id: Optional[str] = None
    max_upload_bytes: int = 8 * 1024 * 1024
    # Public https address of this API, used in links to photos it stores.
    # Optional: defaults to the address the request came in on.
    public_api_url: Optional[str] = None

    # ── Reminders ────────────────────────────────────────────────────────────
    # Daily reminder (local time, 24h) to leaders whose report for the week
    # is still missing, from Tuesday to Saturday. Set to -1 to turn off.
    reminder_hour: int = 18

    # ── Push notifications (Firebase) ────────────────────────────────────────
    firebase_credentials_json: Optional[str] = None

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def r2_configured(self) -> bool:
        return all([self.r2_account_id, self.r2_access_key_id, self.r2_secret_access_key,
                    self.r2_bucket, self.r2_public_url])

    @property
    def appwrite_configured(self) -> bool:
        return all([self.appwrite_endpoint, self.appwrite_project_id,
                    self.appwrite_api_key, self.appwrite_bucket_id])

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
