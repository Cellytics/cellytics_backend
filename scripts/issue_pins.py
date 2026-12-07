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
Each row has a ready-made message and a WhatsApp link that opens a private chat
with that person, so one person can send everything quickly. Mark the "sent"
column as you go, then delete the file.
"""

import argparse
import asyncio
import csv
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from auth import generate_pin, hash_pin  # noqa: E402
from database import AsyncSessionLocal, close_db  # noqa: E402
from models import Cell, Fellowship, SeniorCell, User, Zone  # noqa: E402

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "outputs"

ROLE_LABEL = {
    "zonal_pastor": "Zonal pastor",
    "zonal_admin": "Zonal admin",
    "fellowship_pastor": "Fellowship pastor",
    "senior_cell_leader": "Senior cell leader",
    "cell_leader": "Cell leader",
}
ROLE_ORDER = list(ROLE_LABEL)
DEFAULT_COUNTRY_CODE = "237"

MESSAGE = (
    "Hello {name}, here are your Cellytics sign-in details.\n"
    "Login code: {code}\n"
    "One-time PIN: {pin}\n"
    "Open the Cellytics app and sign in. You will then choose your own PIN. "
    "Keep these details private."
)


def whatsapp_number(phone: str | None) -> str:
    """Digits in international format for wa.me (local Cameroon numbers get 237)."""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 9:
        digits = DEFAULT_COUNTRY_CODE + digits
    return digits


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

        def fellowship_of(user: User, unit) -> str:
            """Name of the fellowship a user serves in ("" for zone-level roles)."""
            if isinstance(unit, Cell):
                unit = units.get(unit.senior_cell_id)
            if isinstance(unit, SeniorCell):
                unit = units.get(unit.fellowship_id)
            if isinstance(unit, Fellowship):
                return unit.name
            return ""

        rows = []
        for user in users:
            attr, _ = ROLE_UNIT.get(user.role, (None, None))
            unit = units.get(getattr(user, attr)) if attr else None
            rows.append({
                "fellowship": fellowship_of(user, unit) or "(Zone)",
                "name": user.name,
                "phone": user.phone,
                "role": ROLE_LABEL.get(user.role, user.role),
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
            message = MESSAGE.format(name=row["name"].split()[0] if row["name"] else "", code=row["login_code"], pin=pin)
            number = whatsapp_number(row["phone"])
            row["message"] = message
            row["whatsapp_link"] = f"https://wa.me/{number}?text={quote(message)}" if number else ""
            row["sent"] = ""
        await session.commit()

    # Zone roles first, then each fellowship: pastor, senior cell leaders, cell leaders.
    rank = {label: i for i, label in enumerate(ROLE_LABEL[r] for r in ROLE_ORDER)}
    rows.sort(key=lambda r: (r["fellowship"] != "(Zone)", r["fellowship"], rank.get(r["role"], 99), r["unit"], r["name"]))

    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / f"issued_pins_{datetime.now():%Y%m%d_%H%M%S}.csv"
    # utf-8-sig so Excel opens accents correctly; one row per person, ready to send.
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=[
            "fellowship", "name", "role", "unit", "phone", "login_code", "pin", "message", "whatsapp_link", "sent",
        ])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Issued {len(rows)} PIN(s). Credentials written to {path}")
    print("Open it in Excel or Google Sheets. For each row, open whatsapp_link (a private chat with the")
    print("message ready), press Send, and mark the 'sent' column. Delete the file when everyone has it.")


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
