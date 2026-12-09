#!/usr/bin/env python3
"""One-off organisation changes requested in December 2026.

1. Move the senior cells "Beacons of Glory" and "Zoe" (with their cells,
   leaders and reports) from "BLW University Of Bamenda" to
   "Blw School of Agriculture".
2. Add the cell "General Assembly GA8" to the "General Assembly" senior cell,
   following the naming of GA1-GA7.

Shows what it would do by default. Nothing changes without --apply:

    python -m scripts.reorganise_units           # dry run
    python -m scripts.reorganise_units --apply   # make the changes

Safe to run twice: units already moved or created are skipped. Login codes
are not changed, so everyone keeps signing in as before.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func, select, update  # noqa: E402

from database import AsyncSessionLocal, engine  # noqa: E402
from models import Cell, Fellowship, SeniorCell, User  # noqa: E402
from routers.admin import generate_login_code  # noqa: E402

FROM_FELLOWSHIP = "BLW University Of Bamenda"
TO_FELLOWSHIP = "Blw School of Agriculture"
MOVE_SENIOR_CELLS = ("Beacons of Glory", "Zoe")

ADD_CELL_TO = ("BLW University Of Bamenda", "General Assembly")
NEW_CELL = "General Assembly GA8"


async def _fellowship(session, name):
    rows = (await session.execute(
        select(Fellowship).where(func.lower(Fellowship.name) == name.lower())
    )).scalars().all()
    if len(rows) != 1:
        raise SystemExit(f"Expected one fellowship named {name!r}, found {len(rows)}")
    return rows[0]


async def _senior_cell(session, fellowship_ids, name):
    return (await session.execute(
        select(SeniorCell).where(func.lower(SeniorCell.name) == name.lower(),
                                 SeniorCell.fellowship_id.in_(fellowship_ids))
    )).scalars().first()


async def move_senior_cells(session, apply: bool) -> list:
    source = await _fellowship(session, FROM_FELLOWSHIP)
    target = await _fellowship(session, TO_FELLOWSHIP)
    notes = []
    for name in MOVE_SENIOR_CELLS:
        sc = await _senior_cell(session, [source.id, target.id], name)
        if sc is None:
            cell = (await session.execute(
                select(Cell).where(func.lower(Cell.name).like(f"%{name.lower()}%"))
            )).scalars().first()
            hint = f" (a cell named {cell.name!r} exists; say which senior cell it belongs under)" \
                if cell else ""
            notes.append(f"NOT FOUND: senior cell {name!r}{hint}")
            continue
        if sc.fellowship_id == target.id:
            notes.append(f"already done: {sc.name} is in {target.name}")
            continue
        cells = (await session.execute(select(Cell).where(Cell.senior_cell_id == sc.id))).scalars().all()
        notes.append(f"move: {sc.name} and its {len(cells)} cells from {source.name} to {target.name}")
        if apply:
            sc.fellowship_id = target.id
            # Users carry their fellowship for scoping; update everyone under it.
            await session.execute(
                update(User)
                .where((User.senior_cell_id == sc.id) | User.cell_id.in_([c.id for c in cells]))
                .values(fellowship_id=target.id, zone_id=target.zone_id)
            )
    return notes


async def add_cell(session, apply: bool) -> list:
    fellowship = await _fellowship(session, ADD_CELL_TO[0])
    sc = await _senior_cell(session, [fellowship.id], ADD_CELL_TO[1])
    if sc is None:
        return [f"NOT FOUND: senior cell {ADD_CELL_TO[1]!r} in {fellowship.name}"]
    exists = await session.scalar(
        select(Cell.id).where(Cell.senior_cell_id == sc.id, func.lower(Cell.name) == NEW_CELL.lower())
    )
    if exists:
        return [f"already done: {NEW_CELL} exists in {sc.name}"]
    if not apply:
        return [f"create: cell {NEW_CELL} in {sc.name} (meets on Monday, no leader yet)"]
    code = await generate_login_code(session, Cell)
    session.add(Cell(name=NEW_CELL, senior_cell_id=sc.id, default_meeting_day="monday",
                     is_active=True, login_code=code))
    return [f"create: cell {NEW_CELL} in {sc.name}, login code {code} "
            "(assign its leader in the dashboard)"]


async def main(apply: bool) -> None:
    async with AsyncSessionLocal() as session:
        notes = await move_senior_cells(session, apply) + await add_cell(session, apply)
        if apply:
            await session.commit()
    await engine.dispose()
    print("APPLIED" if apply else "DRY RUN (nothing changed; use --apply)")
    for note in notes:
        print(" -", note)


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
