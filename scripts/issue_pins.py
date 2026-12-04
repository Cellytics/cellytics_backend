#!/usr/bin/env python3
"""Issue new random one-time PINs and write them to a private CSV.

Use after migration 0002 to replace the shared default PIN. By default only
users who have not yet chosen their own PIN (must_change_pin = true) get a new
one. Each user must change the issued PIN at first login.

    python -m scripts.issue_pins            # dry run: shows who would get a PIN
    python -m scripts.issue_pins --confirm  # issues PINs, writes outputs/issued_pins_<ts>.csv

Options:
    --all       also reset users who already chose their own PIN
    --confirm   actually write to the database

The CSV contains live credentials. It is written to outputs/ (git-ignored).
Distribute each row privately to its owner, then delete the file.
"""

import argparse
import asyncio
import csv
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from auth import generate_pin, hash_pin  # noqa: E402
from database import AsyncSessionLocal, close_db  # noqa: E402
from models import Cell, Fellowship, SeniorCell, User, Zone  # noqa: E402

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "outputs"

ROLE_UNIT = {
    "cell_leader": ("cell_id", Cell),
    "senior_cell_leader": ("senior_cell_id", SeniorCell),
    "fellowship_pastor": ("fellowship_id", Fellowship),
    "zonal_admin": ("zone_id", Zone),
    "zonal_pastor": ("zone_id", Zone),
}


async def main(confirm: bool, include_all: bool) -> None:
    async with AsyncSessionLocal() as session:
        query = select(User).where(User.is_active.is_(True)).order_by(User.role, User.name)
        if not include_all:
            query = query.where(User.must_change_pin.is_(True))
        users = (await session.execute(query)).scalars().all()

        units = {}
        for model in (Cell, SeniorCell, Fellowship, Zone):
            for unit in (await session.execute(select(model))).scalars():
                units[unit.id] = unit

        rows = []
        for user in users:
            attr, _ = ROLE_UNIT.get(user.role, (None, None))
            unit = units.get(getattr(user, attr)) if attr else None
            rows.append({
                "name": user.name,
                "phone": user.phone,
                "role": user.role,
                "unit": unit.name if unit else "",
                "login_code": user.login_code or (unit.login_code if unit else "") or "",
                "pin": "",
                "_user": user,
            })

        print(f"{len(rows)} active user(s) {'(all)' if include_all else 'still on an admin-issued PIN'}.")
        missing_code = [r for r in rows if not r["login_code"]]
        if missing_code:
            print(f"WARNING: {len(missing_code)} user(s) have no login code and cannot log in:")
            for r in missing_code:
                print(f"  - {r['name']} ({r['role']})")

        if not confirm:
            print("Dry run. Re-run with --confirm to issue PINs.")
            return

        for row in rows:
            pin = generate_pin()
            user = row.pop("_user")
            user.pin_hash = hash_pin(pin)
            user.must_change_pin = True
            user.failed_login_attempts = 0
            user.locked_until = None
            user.token_version = (user.token_version or 0) + 1
            row["pin"] = pin
        await session.commit()

    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / f"issued_pins_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["name", "phone", "role", "unit", "login_code", "pin"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Issued {len(rows)} PIN(s). Credentials written to {path}")
    print("Share each row privately with its owner, then delete the file.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--confirm", action="store_true")
    parser.add_argument("--all", action="store_true", dest="include_all")
    args = parser.parse_args()

    async def run():
        try:
            await main(args.confirm, args.include_all)
        finally:
            await close_db()

    asyncio.run(run())
