#!/usr/bin/env python3
"""Bring the database schema up to date.

    python -m scripts.migrate           # show current and target revisions
    python -m scripts.migrate --apply   # apply pending migrations

The production database predates Alembic (it was created by hand). If it has
the app's tables but no alembic_version table, it is stamped at the baseline
revision first, so the baseline's CREATE TABLEs are never run against it.
"""

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from alembic.script import ScriptDirectory  # noqa: E402
from sqlalchemy import inspect  # noqa: E402

from database import engine  # noqa: E402

BASELINE = "0001_baseline"


async def _state():
    async with engine.connect() as conn:
        def inspect_tables(sync_conn):
            names = set(inspect(sync_conn).get_table_names())
            version = None
            if "alembic_version" in names:
                version = sync_conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
            return names, version
        result = await conn.run_sync(inspect_tables)
    await engine.dispose()
    return result


def main() -> None:
    cfg = Config(str(ROOT / "alembic.ini"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    tables, version = asyncio.run(_state())
    legacy = "users" in tables and version is None

    print(f"Current revision: {version or ('none (pre-Alembic schema)' if legacy else 'none (empty database)')}")
    print(f"Target revision:  {head}")
    if version == head:
        print("Up to date.")
        return
    if "--apply" not in sys.argv:
        print("Run with --apply to migrate.")
        return

    if legacy:
        print(f"Stamping existing schema as {BASELINE}")
        command.stamp(cfg, BASELINE)
    command.upgrade(cfg, "head")
    print("Done.")


if __name__ == "__main__":
    main()
