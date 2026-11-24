"""
Seed Script for BLW Cell Track Database
Populates Zone B (Cameroon) with the ACTUAL fellowship / senior cell / cell
structure as supplied by the zone (see FELLOWSHIP_STRUCTURE below).

DESTRUCTIVE: drops and recreates every table. For local development only.
Every seeded user gets PIN 123456 and must change it at first login.

Run (from the repo root, against a LOCAL database):
    ENVIRONMENT=development python -m scripts.seed_dev_database --drop-everything

Afterwards mark the schema as current for Alembic:
    alembic stamp head
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy import text, select
from datetime import datetime, date, timedelta

from config import get_settings
from database import engine
from models import Base, Zone, Fellowship, SeniorCell, Cell, User, CellReport
from auth import hash_pin

AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def _refuse_unless_safe() -> None:
    settings = get_settings()
    if settings.environment.lower() not in {"development", "test"}:
        sys.exit(f"Refusing to seed: ENVIRONMENT={settings.environment!r}. "
                 "This script drops every table and is for local development only.")
    if "--drop-everything" not in sys.argv:
        sys.exit("Refusing to seed without --drop-everything (this deletes ALL data).")
    host = settings.database_url.split("@")[-1].split("/")[0]
    if "neon.tech" in host or "render.com" in host:
        sys.exit(f"Refusing to seed a hosted database ({host}). Use a local database.")

# ═══════════════════════════════════════════════════════════
# ACTUAL ZONE STRUCTURE (as supplied)
# ═══════════════════════════════════════════════════════════
#
# Each fellowship entry has:
#   name, location, senior_cells
#
# Each senior_cell entry is a tuple:
#   (senior_cell_name, cell_prefix_or_None, list_of_cell_numbers)
#
#   - cell_prefix_or_None:
#       None   → cells are named "<Senior Cell Name> <n>"        e.g. "Mimshack 1"
#       "XX"   → cells are named "<Senior Cell Name> XX<n>"      e.g. "General Assembly GA1"
#   - list_of_cell_numbers:
#       explicit list of ints, so ranges/gaps are controlled exactly
#       (e.g. Phronetic Overcomers 2-4 -> [2, 3, 4], NOT [1,2,3,4])
#   - a senior cell with a single cell and no numbering (e.g. "Professionals",
#     "Overcomers" under Equatorial Guinea, "Rhema cell") uses cell_numbers=[]
#     which means: create exactly ONE cell, named identically to the senior
#     cell (no number appended).
#
# Fellowships not given any senior-cell data below (CAR Mission, BLW National
# Polytechnic Yaounde, Sao Tome Fellowship, Libreville Extension) are kept in
# the zone but seeded with ZERO senior cells / cells, per instruction for CAR
# and by extension applied to the others since no structure was supplied for
# them either. Flag this to confirm it's the intended treatment for those three.
#
# AMBIGUITY FLAGGED: "Phronetic Overcomers 2-4" — interpreted as cells
# numbered 2, 3, 4 (three cells), NOT 1 through 4. If you meant 1-4, change
# the list below to [1, 2, 3, 4].

FELLOWSHIP_STRUCTURE = [
    {
        "name": "BLW University Of Bamenda",
        "location": "Bambili, North West Region",
        "senior_cells": [
            ("General Assembly", "GA", list(range(1, 8))),      # GA1..GA7
            ("Beacons of Glory", None, list(range(1, 7))),      # Beacons of Glory 1..6
            ("Mimshack", None, list(range(1, 7))),               # Mimshack 1..6
            ("Professionals", None, []),                         # single cell, no numbering
            ("Overcomers", None, [1, 2, 3]),                     # Overcomers 1..3
        ],
    },
    {
        "name": "BLW University Of Yaounde II",
        "location": "Yaounde, Center Region",
        "senior_cells": [
            ("Light Cell", None, []),
            ("Epigenesis", None, []),
            ("Gospel Cell", None, []),
        ],
    },
    {
        "name": "BLW Faculty Of Health Science",
        "location": "Yaounde, Center Region",
        "senior_cells": [
            ("Prolific Overcomers", None, list(range(1, 9))),    # Prolific Overcomers 1..8
            ("Phronetic Overcomers", None, [2, 3, 4]),           # SEE AMBIGUITY NOTE ABOVE
        ],
    },
    {
        "name": "BLW National Polytechnic Bamenda",
        "location": "Bamenda, North West Region",
        "senior_cells": [
            ("Royalty Cell", None, [1, 2]),                      # Royalty Cell 1..2
            ("Ambassadors", None, [1, 2, 3]),                    # Ambassadors 1..3
        ],
    },
    {
        "name": "Equatorial Guinea",
        "location": "Malabo, Equatorial Guinea",
        "senior_cells": [
            ("Overcomers", None, []),                            # single cell, no numbering
        ],
    },
    {
        "name": "BLW ISSTEK",
        "location": "Cameroon",
        "senior_cells": [
            ("Rhema Cell", None, []),                            # single cell, no numbering
        ],
    },
    # ── Fellowships kept with NO senior cells / cells (no structure supplied) ──
    {
        "name": "CAR Mission",
        "location": "Bangui, Central African Republic",
        "senior_cells": [],   # explicitly instructed: keep fellowship, no cells
    },
    {
        "name": "Sao Tome Fellowship",
        "location": "Sao Tome, Sao Tome & Principe",
        "senior_cells": [],   # no structure supplied
    },
]

PASTOR_NAMES = {
    "BLW University Of Bamenda": "Pastor Stanley N",
    "BLW University Of Yaounde II": "Pastor Nelson Yembe",
    "BLW Faculty Of Health Science": "Pastor David Siantou",
    "BLW National Polytechnic Bamenda": "Pastor Njini Rabiatu",
    "Equatorial Guinea": "Pastor Emmanuel Kevin",
    "BLW ISSTEK": "Pastor Grace Dschang",
    "CAR Mission": "Pastor Che Titus",
    "Sao Tome Fellowship": "Pastor Rebecca Sao Tome",
}

MEETING_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _cell_name(sc_name: str, prefix, cell_num) -> str:
    """
    Build the display name for a cell under a senior cell.

    cell_num is None  -> single unnumbered cell, name == senior cell name
    prefix is None     -> "<sc_name> <n>"          e.g. "Mimshack 3"
    prefix is not None -> "<sc_name> <prefix><n>"  e.g. "General Assembly GA3"
    """
    if cell_num is None:
        return sc_name
    if prefix is None:
        return f"{sc_name} {cell_num}"
    return f"{sc_name} {prefix}{cell_num}"


async def seed_fellowship_structure(session: AsyncSession, zone_b_id: int):
    """
    Creates all fellowships, their pastors, senior cells, senior cell leaders,
    cells, and cell leaders based on FELLOWSHIP_STRUCTURE.

    Phone number ranges (kept distinct per role to avoid collisions):
        Fellowship Pastors     : +237690200XXX  (sequential per fellowship, 3-digit)
        Senior Cell Leaders    : +237690300XXX  (sequential across whole zone, 3-digit)
        Cell Leaders           : +237690400XXX  (sequential across whole zone, 3-digit)

    Returns the list of created Fellowship objects and the list of created
    Cell objects (needed later for sample report generation).
    """

    print("\n🌱 Seeding fellowships, senior cells, and cells...\n")

    fellowships = []
    all_cells = []

    pastor_counter = 0
    senior_cl_counter = 0
    cell_leader_counter = 0

    for f_index, f_data in enumerate(FELLOWSHIP_STRUCTURE):
        # Create fellowship and assign a simple login code (F1, F2, ...)
        fellowship = Fellowship(
            name=f_data["name"],
            location=f_data["location"],
            zone_id=zone_b_id,
        )
        fellowship.login_code = f"F{f_index+1}"
        session.add(fellowship)
        await session.flush()
        fellowships.append(fellowship)
        print(f"✅ Fellowship: {fellowship.name} (code={fellowship.login_code})")

        # Fellowship pastor
        pastor_counter += 1
        pastor_name = PASTOR_NAMES.get(f_data["name"], f"Pastor {f_data['name']}")
        pastor = User(
            phone=f"+237690200{pastor_counter:03d}",
            name=pastor_name,
            pin_hash=hash_pin("123456"),
            role="fellowship_pastor",
            fellowship_id=fellowship.id,
            zone_id=zone_b_id,
            is_active=True,
        )
        # Pastor uses the fellowship login code
        pastor.login_code = fellowship.login_code
        session.add(pastor)
        await session.flush()
        print(f"   ✅ Pastor: {pastor_name}  ({pastor.phone}) code={pastor.login_code}")

        if not f_data["senior_cells"]:
            print(f"   ⚠️  No senior cells / cells for this fellowship (none supplied)\n")
            continue

        # Senior cells + cells
        for sc_index, (sc_name, prefix, cell_numbers) in enumerate(f_data["senior_cells"]):
            senior_cell = SeniorCell(
                name=sc_name,
                fellowship_id=fellowship.id,
            )
            # Senior cell login code: F{f}_SC{s}
            senior_cell.login_code = f"F{f_index+1}_SC{sc_index+1}"
            session.add(senior_cell)
            await session.flush()

            senior_cl_counter += 1
            senior_cl = User(
                phone=f"+237690300{senior_cl_counter:03d}",
                name=f"Elder - {sc_name} ({fellowship.name[:20]})",
                pin_hash=hash_pin("123456"),
                role="senior_cell_leader",
                senior_cell_id=senior_cell.id,
                fellowship_id=fellowship.id,
                zone_id=zone_b_id,
                is_active=True,
            )
            # leader uses senior cell login code
            senior_cl.login_code = senior_cell.login_code
            session.add(senior_cl)
            await session.flush()

            print(f"   ✅ Senior Cell: {sc_name}  (leader: {senior_cl.phone}) code={senior_cl.login_code}")

            # Single unnumbered cell case
            if not cell_numbers:
                cell_name = _cell_name(sc_name, prefix, None)
                cell = Cell(
                    name=cell_name,
                    senior_cell_id=senior_cell.id,
                    default_meeting_day=MEETING_DAYS[0],
                    meeting_time=None,
                )
                # cell code
                cell.login_code = f"F{f_index+1}_SC{sc_index+1}_C1"
                session.add(cell)
                await session.flush()
                all_cells.append(cell)

                cell_leader_counter += 1
                cell_leader = User(
                    phone=f"+237690400{cell_leader_counter:03d}",
                    name=f"Leader - {cell_name}",
                    pin_hash=hash_pin("123456"),
                    role="cell_leader",
                    cell_id=cell.id,
                    senior_cell_id=senior_cell.id,
                    fellowship_id=fellowship.id,
                    zone_id=zone_b_id,
                    is_active=True,
                )
                # leader uses cell login code
                cell_leader.login_code = cell.login_code
                session.add(cell_leader)
                await session.flush()
                print(f"      ✅ {cell_name}  (phone: {cell_leader.phone}) code={cell_leader.login_code}")
                continue

            # Numbered cells case
            for idx, cell_num in enumerate(cell_numbers):
                cell_name = _cell_name(sc_name, prefix, cell_num)
                cell = Cell(
                    name=cell_name,
                    senior_cell_id=senior_cell.id,
                    default_meeting_day=MEETING_DAYS[idx % len(MEETING_DAYS)],
                    meeting_time=None,
                )
                # numbered cell code
                cell.login_code = f"F{f_index+1}_SC{sc_index+1}_C{idx+1}"
                session.add(cell)
                await session.flush()
                all_cells.append(cell)

                cell_leader_counter += 1
                cell_leader = User(
                    phone=f"+237690400{cell_leader_counter:03d}",
                    name=f"Leader - {cell_name}",
                    pin_hash=hash_pin("123456"),
                    role="cell_leader",
                    cell_id=cell.id,
                    senior_cell_id=senior_cell.id,
                    fellowship_id=fellowship.id,
                    zone_id=zone_b_id,
                    is_active=True,
                )
                cell_leader.login_code = cell.login_code
                session.add(cell_leader)
                await session.flush()
                print(f"      ✅ {cell_name}  (phone: {cell_leader.phone}) code={cell_leader.login_code}")

        print()

    await session.flush()

    print(f"✅ Total fellowships : {len(fellowships)}")
    print(f"✅ Total cells       : {len(all_cells)}")
    print(f"✅ Total pastors     : {pastor_counter}")
    print(f"✅ Total senior CLs  : {senior_cl_counter}")
    print(f"✅ Total cell leaders: {cell_leader_counter}\n")

    return fellowships, all_cells

    return fellowships, all_cells


async def seed_database():
    """Populate database with actual Zone B structure"""

    # ═══════════════════════════════════════════════════════════
    # STEP 1: DROP ALL TABLES (HANDLE CIRCULAR DEPS)
    # ═══════════════════════════════════════════════════════════

    async with engine.begin() as conn:
        print("🗑️  Dropping existing tables...")

        await conn.execute(text("DROP TABLE IF EXISTS cell_reports CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS sync_queue CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS notifications CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS users CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS cells CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS senior_cells CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS fellowships CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS zones CASCADE;"))
        await conn.execute(text("DROP TABLE IF EXISTS regions CASCADE;"))

        print("✅ Tables dropped")

        # ═══════════════════════════════════════════════════════════
        # STEP 2: RECREATE ALL TABLES
        # ═══════════════════════════════════════════════════════════

        print("🏗️  Creating tables...")
        await conn.run_sync(Base.metadata.create_all)
        print("✅ Tables created")

    # ═══════════════════════════════════════════════════════════
    # STEP 3: POPULATE DATA
    # ═══════════════════════════════════════════════════════════

    async with AsyncSessionLocal() as session:
        print("\n🌱 Seeding Zone B (Cameroon)...\n")

        # ───────────────────────────────────────────────────────
        # CREATE ZONE B
        # ───────────────────────────────────────────────────────

        zone_b = Zone(
            name="Cameroon Zone B",
            location="Cameroon (Bamenda, Yaounde, Dschang, CAR, Eq. Guinea, Sao Tome)",
            description="BLW Cameroon Zone B : East & Central Africa Region"
        )
        zone_b.login_code = "ZB"
        session.add(zone_b)
        await session.flush()
        zone_b_id = zone_b.id
        print(f"✅ Zone B created: {zone_b_id}")

        # ───────────────────────────────────────────────────────
        # CREATE SYSTEM ADMIN (NO ZONE ASSIGNMENT)
        # ───────────────────────────────────────────────────────

        system_admin = User(
            phone="+237690000000",
            name="System Admin",
            pin_hash=hash_pin("123456"),
            role="system_admin",
            is_active=True
        )
        session.add(system_admin)
        await session.flush()
        print(f"✅ System Admin created: +237690000000 / 123456")

        # ───────────────────────────────────────────────────────
        # CREATE ZONAL ADMIN (ZONE ASSIGNED)
        # ───────────────────────────────────────────────────────

        zonal_admin = User(
            phone="+237690100001",
            name="Zonal Secretary : BLW Cameroon Zone B",
            pin_hash=hash_pin("123456"),
            role="zonal_admin",
            zone_id=zone_b_id,
            is_active=True
        )
        session.add(zonal_admin)
        await session.flush()
        print(f"✅ Zonal Admin created: +237690100001 / 123456\n")

        # ───────────────────────────────────────────────────────
        # SEED FELLOWSHIPS, SENIOR CELLS, CELLS (actual structure)
        # ───────────────────────────────────────────────────────

        fellowships, all_cells = await seed_fellowship_structure(session, zone_b_id)

        # ───────────────────────────────────────────────────────
        # CREATE SAMPLE REPORTS (up to 30 cells with reports)
        # ───────────────────────────────────────────────────────

        report_count = 0
        sample_cells = all_cells[:30]

        for i, cell in enumerate(sample_cells):
            # Get cell leader
            cell_leader = None
            for user in session.identity_map.values():
                if isinstance(user, User) and user.cell_id == cell.id:
                    cell_leader = user
                    break

            if cell_leader is None:
                continue

            meeting_date = date.today() - timedelta(days=date.today().weekday() + 1)
            week_start = meeting_date - timedelta(days=meeting_date.weekday())
            week_end = week_start + timedelta(days=6)
            submission_deadline = datetime.combine(week_end, datetime.min.time()).replace(hour=9)

            report = CellReport(
                cell_id=cell.id,
                submitted_by_id=cell_leader.id,
                meeting_date=meeting_date,
                week_start_date=week_start,
                week_end_date=week_end,
                actual_meeting_day="sunday",
                submission_deadline=submission_deadline,
                status="submitted",
                submitted_at=datetime.utcnow(),
                meeting_type="Bible Study",
                meeting_duration=90,
                total_attendance=20 + (i % 30),
                first_timers=i % 5,
                number_saved=i % 3,
                filled_holy_ghost=i % 2,
                new_members=i % 2,
                souls_retained=i % 4,
                souls_won=i % 3,
                souls_on_tracker=5 + (i % 10),
                finance_oblation=5000,
                finance_offerings=3000,
                finance_tithes=8000,
                finance_thanksgiving=2000,
                finance_seed=1000,
                finance_partnership=0,
                finance_first_fruits=0,
                finance_total=19000,
                testimonies=f"Amazing week with {i % 3} souls won!",
                challenges="None major",
                pastors_remarks="Excellent work"
            )
            session.add(report)
            report_count += 1

        await session.flush()
        await session.commit()

        print(f"\n✅ {report_count} Sample reports created\n")

        print("=" * 60)
        print("🎉 DATABASE SEEDING COMPLETE!")
        print("=" * 60)
        print("\n📊 SUMMARY:")
        print(f"  Zones:                1")
        print(f"  Fellowships:          {len(fellowships)}")
        print(f"  Cells (total):        {len(all_cells)}")
        print(f"  Sample Reports:       {report_count}")

        print("\n📱 TEST CREDENTIALS:")
        print(f"  System Admin:         +237690000000 / 123456")
        print(f"  Zonal Admin:          +237690100001 / 123456")
        print(f"  Fellowship Pastor:    +237690200001 / 123456")
        print(f"  Senior Cell Leader:   +237690300001 / 123456")
        print(f"  Cell Leader:          +237690400001 / 123456")

        print("\n🔗 Test Login: http://localhost:8000/docs")
        print("=" * 60)


if __name__ == "__main__":
    _refuse_unless_safe()
    asyncio.run(seed_database())











# """
# Seed Script for BLW Cell Track Database
# Populates Zone B (Cameroon) with realistic test data
# Run once: python seed_database.py
# """

# import asyncio
# from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
# from sqlalchemy import text, select
# from datetime import datetime, date, timedelta
# import os
# from dotenv import load_dotenv

# # Import your models
# from database import ASYNC_DATABASE_URL
# from models import Base, Zone, Fellowship, SeniorCell, Cell, User, CellReport
# from auth import hash_pin

# load_dotenv()

# # Setup async session
# engine = create_async_engine(ASYNC_DATABASE_URL, echo=False)
# AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# # ═══════════════════════════════════════════════════════════
# # UBA-SPECIFIC DATA
# # ═══════════════════════════════════════════════════════════

# # Cell naming convention:
# #   If a senior cell has a short abbreviation → use it as a prefix:
# #       "General Assembly" → "General Assembly GA1", "General Assembly GA2", ...
# #       "Prolific Overcomers" → "Prolific Overcomers PO1", ...
# #       "Phronetic Overcomers" → "Phronetic Overcomers PhO1", ...
# #   If no distinct abbreviation (name IS the prefix) → just use a number:
# #       "Zoe"      → "Zoe 1", "Zoe 2", ..., "Zoe 7"
# #       "Mimshack" → "Mimshack 1", "Mimshack 2", ..., "Mimshack 7"

# UBA_SENIOR_CELLS = [
#     "General Assembly",
#     "Zoe",
#     "Mimshack",
#     "Prolific Overcomers",
#     "Phronetic Overcomers",
# ]

# # Maps senior cell name → prefix used in child cell names.
# # None means the cell is numbered with a plain space: "Zoe 1", "Mimshack 1", etc.
# UBA_CELL_PREFIX = {
#     "General Assembly":    "GA",   # → "General Assembly GA1"
#     "Zoe":                 None,   # → "Zoe 1"
#     "Mimshack":            None,   # → "Mimshack 1"
#     "Prolific Overcomers": "PO",   # → "Prolific Overcomers PO1"
#     "Phronetic Overcomers":"PhO",  # → "Phronetic Overcomers PhO1"
# }

# # Number of cells per senior cell (change here to apply everywhere)
# UBA_CELLS_PER_SENIOR = 7


# def _uba_cell_name(sc_name: str, cell_num: int) -> str:
#     """
#     Build the display name for a UBA cell.

#     Examples
#     --------
#     _uba_cell_name("General Assembly", 1)    → "General Assembly GA1"
#     _uba_cell_name("Zoe", 3)                 → "Zoe 3"
#     _uba_cell_name("Mimshack", 5)            → "Mimshack 5"
#     _uba_cell_name("Prolific Overcomers", 2) → "Prolific Overcomers PO2"
#     _uba_cell_name("Phronetic Overcomers", 7)→ "Phronetic Overcomers PhO7"
#     """
#     prefix = UBA_CELL_PREFIX[sc_name]
#     if prefix is None:
#         # Plain numbered: "Zoe 1", "Mimshack 3", etc.
#         return f"{sc_name} {cell_num}"
#     else:
#         # Abbreviated: "General Assembly GA1", "Prolific Overcomers PO2", etc.
#         return f"{sc_name} {prefix}{cell_num}"


# async def seed_uba_specific(session: AsyncSession, zone_b_id: int):
#     """
#     Find BLW University of Bamenda fellowship and replace its senior cells / cells
#     with the exact structure specified. Does NOT touch any other fellowship.

#     Senior cells  : General Assembly, Zoe, Mimshack, Prolific Overcomers, Phronetic Overcomers
#     Cells per SC  : 7  (UBA_CELLS_PER_SENIOR)
#     Naming examples
#         General Assembly  → General Assembly GA1 … General Assembly GA7
#         Zoe               → Zoe 1 … Zoe 7
#         Mimshack          → Mimshack 1 … Mimshack 7
#         Prolific Overcomers  → Prolific Overcomers PO1 … Prolific Overcomers PO7
#         Phronetic Overcomers → Phronetic Overcomers PhO1 … Phronetic Overcomers PhO7
#     """

#     print("\n🎯 Seeding UBA-specific structure...\n")

#     # ── Find UBA fellowship ─────────────────────────────────
#     result = await session.execute(
#         select(Fellowship).where(Fellowship.name == "BLW University Of Bamenda")
#     )
#     uba = result.scalar_one_or_none()

#     if uba is None:
#         print("❌ BLW University Of Bamenda fellowship not found. Aborting UBA seed.")
#         return

#     print(f"✅ Found fellowship: {uba.name} (id={uba.id})")

#     # ── Wipe existing UBA senior cells (cascades to cells & users) ──
#     existing_sc_res = await session.execute(
#         select(SeniorCell).where(SeniorCell.fellowship_id == uba.id)
#     )
#     for sc in existing_sc_res.scalars().all():
#         cells_res = await session.execute(
#             select(Cell).where(Cell.senior_cell_id == sc.id)
#         )
#         for cell in cells_res.scalars().all():
#             await session.execute(
#                 text("DELETE FROM users WHERE cell_id = :cid"), {"cid": cell.id}
#             )
#             await session.execute(
#                 text("DELETE FROM cell_reports WHERE cell_id = :cid"), {"cid": cell.id}
#             )
#             await session.delete(cell)

#         await session.execute(
#             text("DELETE FROM users WHERE senior_cell_id = :scid"), {"scid": sc.id}
#         )
#         await session.delete(sc)

#     await session.flush()
#     print("🗑️  Cleared old UBA senior cells, cells, and their leaders\n")

#     # ── Phone counters — 900-series avoids collision with generic seed ──
#     # Generic seed:  senior CLs → +237690300001..012
#     #                cell leaders → +237690400001..072
#     # UBA senior CLs → +2376909{900xx}   e.g. +237690900901
#     # UBA cell leaders → +2376908{900xx} e.g. +237690800901
#     sc_leader_counter = 900
#     cell_leader_counter = 900

#     meeting_days = ["monday", "tuesday", "wednesday", "thursday",
#                     "friday", "saturday", "sunday"]

#     for sc_name in UBA_SENIOR_CELLS:

#         # ── Create senior cell ──────────────────────────────
#         senior_cell = SeniorCell(
#             name=sc_name,
#             fellowship_id=uba.id,
#         )
#         session.add(senior_cell)
#         await session.flush()

#         # ── Create senior cell leader ───────────────────────
#         sc_leader_counter += 1
#         sc_leader = User(
#             phone=f"+237690900{sc_leader_counter}",
#             name=f"Elder - {sc_name}",
#             pin_hash=hash_pin("123456"),
#             role="senior_cell_leader",
#             senior_cell_id=senior_cell.id,
#             fellowship_id=uba.id,
#             zone_id=zone_b_id,
#             is_active=True,
#         )
#         session.add(sc_leader)
#         await session.flush()

#         print(f"  ✅ Senior Cell : {sc_name}  (leader phone: {sc_leader.phone})")

#         # ── Create cells ────────────────────────────────────
#         for cell_num in range(1, UBA_CELLS_PER_SENIOR + 1):
#             cell_name = _uba_cell_name(sc_name, cell_num)

#             cell = Cell(
#                 name=cell_name,
#                 senior_cell_id=senior_cell.id,
#                 default_meeting_day=meeting_days[(cell_num - 1) % len(meeting_days)],
#                 meeting_time=None,
#             )
#             session.add(cell)
#             await session.flush()

#             cell_leader_counter += 1
#             cell_leader = User(
#                 phone=f"+237690800{cell_leader_counter}",
#                 name=f"Leader - {cell_name}",
#                 pin_hash=hash_pin("123456"),
#                 role="cell_leader",
#                 cell_id=cell.id,
#                 senior_cell_id=senior_cell.id,
#                 fellowship_id=uba.id,
#                 zone_id=zone_b_id,
#                 is_active=True,
#             )
#             session.add(cell_leader)
#             print(f"      ✅ {cell_name}  (phone: {cell_leader.phone})")

#         await session.flush()

#     await session.flush()

#     total_cells = len(UBA_SENIOR_CELLS) * UBA_CELLS_PER_SENIOR
#     print(f"\n✅ UBA structure seeded:")
#     print(f"   Senior Cells  : {len(UBA_SENIOR_CELLS)}")
#     print(f"   Cells         : {total_cells}")
#     print(f"   Leaders total : {len(UBA_SENIOR_CELLS) + total_cells}")


# async def seed_database():
#     """Populate database with test data"""
    
#     # ═══════════════════════════════════════════════════════════
#     # STEP 1: DROP ALL TABLES (HANDLE CIRCULAR DEPS)
#     # ═══════════════════════════════════════════════════════════
    
#     async with engine.begin() as conn:
#         print("🗑️  Dropping existing tables...")
        
#         # Drop in reverse order of dependencies
#         await conn.execute(text("DROP TABLE IF EXISTS cell_reports CASCADE;"))
#         await conn.execute(text("DROP TABLE IF EXISTS sync_queue CASCADE;"))
#         await conn.execute(text("DROP TABLE IF EXISTS notifications CASCADE;"))
#         await conn.execute(text("DROP TABLE IF EXISTS users CASCADE;"))
#         await conn.execute(text("DROP TABLE IF EXISTS cells CASCADE;"))
#         await conn.execute(text("DROP TABLE IF EXISTS senior_cells CASCADE;"))
#         await conn.execute(text("DROP TABLE IF EXISTS fellowships CASCADE;"))
#         await conn.execute(text("DROP TABLE IF EXISTS zones CASCADE;"))
#         await conn.execute(text("DROP TABLE IF EXISTS regions CASCADE;"))
        
#         print("✅ Tables dropped")
        
#         # ═══════════════════════════════════════════════════════════
#         # STEP 2: RECREATE ALL TABLES
#         # ═══════════════════════════════════════════════════════════
        
#         print("🏗️  Creating tables...")
#         await conn.run_sync(Base.metadata.create_all)
#         print("✅ Tables created")
    
#     # ═══════════════════════════════════════════════════════════
#     # STEP 3: POPULATE DATA
#     # ═══════════════════════════════════════════════════════════
    
#     async with AsyncSessionLocal() as session:
#         print("\n🌱 Seeding Zone B (Cameroon)...\n")
        
#         # ───────────────────────────────────────────────────────
#         # CREATE ZONE B
#         # ───────────────────────────────────────────────────────
        
#         zone_b = Zone(
#             name="Cameroon Zone B",
#             location="Cameroon (Bamenda, Yaounde, Dschang, CAR, Eq. Guinea, Sao Tome)",
#             description="BLW Cameroon Zone B : East & Central Africa Region"
#         )
#         session.add(zone_b)
#         await session.flush()
#         zone_b_id = zone_b.id
#         print(f"✅ Zone B created: {zone_b_id}")
        
#         # ───────────────────────────────────────────────────────
#         # CREATE SYSTEM ADMIN (NO ZONE ASSIGNMENT)
#         # ───────────────────────────────────────────────────────
        
#         system_admin = User(
#             phone="+237690000000",
#             name="System Admin",
#             pin_hash=hash_pin("123456"),
#             role="system_admin",
#             is_active=True
#         )
#         session.add(system_admin)
#         await session.flush()
#         print(f"✅ System Admin created: +237690000000 / 123456")
        
#         # ───────────────────────────────────────────────────────
#         # CREATE ZONAL ADMIN (ZONE ASSIGNED)
#         # ───────────────────────────────────────────────────────
        
#         zonal_admin = User(
#             phone="+237690100001",
#             name="Zonal Secretary : BLW Cameroon Zone B",
#             pin_hash=hash_pin("123456"),
#             role="zonal_admin",
#             zone_id=zone_b_id,
#             is_active=True
#         )
#         session.add(zonal_admin)
#         await session.flush()
#         print(f"✅ Zonal Admin created: +237690100001 / 123456\n")
        
#         # ───────────────────────────────────────────────────────
#         # CREATE FELLOWSHIPS (9 total)
#         # ───────────────────────────────────────────────────────
        
#         fellowships_data = [
#             ("BLW University Of Bamenda", "Bambili, North West Region"),
#             ("BLW National Polytechnic Yaounde", "Yaounde, Center Region"),
#             ("BLW Siantou", "Yaounde, Center Region"),
#             ("BLW University Of Dschang", "Dschang, West Region"),
#             ("BLW National Polytechnic Bamenda", "Bamenda, North West Region"),
#             ("CAR Mission", "Bangui, Central African Republic"),
#             ("Equatorial Guinea", "Malabo, Equatorial Guinea"),
#             ("Sao Tome Fellowship", "Sao Tome, Sao Tome & Principe"),
#             ("Libreville Extension", "Libreville, Gabon"),
#         ]
        
#         fellowships = []
#         for i, (name, location) in enumerate(fellowships_data):
#             fellowship = Fellowship(
#                 name=name,
#                 location=location,
#                 zone_id=zone_b_id
#             )
#             session.add(fellowship)
#             await session.flush()
#             fellowships.append(fellowship)
#             print(f"  ✅ Fellowship {i+1}: {name}")
        
#         # ───────────────────────────────────────────────────────
#         # CREATE FELLOWSHIP PASTORS (1 per fellowship)
#         # ───────────────────────────────────────────────────────
        
#         pastor_names = [
#             "Pastor Stanley N",
#             "Pastor Nelson Yembe",
#             "Pastor David Siantou",
#             "Pastor Grace Dschang",
#             "Pastor Njini Rabiatu",
#             "Pastor Che Titus",
#             "Pastor Emmanuel Kevin",
#             "Pastor Rebecca Sao Tome",
#             "Pastor Michael Congo",
#         ]
        
#         print()
#         for i, (fellowship, pastor_name) in enumerate(zip(fellowships, pastor_names)):
#             pastor = User(
#                 phone=f"+237690200{i:03d}",
#                 name=pastor_name,
#                 pin_hash=hash_pin("123456"),
#                 role="fellowship_pastor",
#                 fellowship_id=fellowship.id,
#                 zone_id=zone_b_id,
#                 is_active=True
#             )
#             session.add(pastor)
#             print(f"  ✅ Pastor: {pastor_name}")
        
#         await session.flush()
        
#         # ───────────────────────────────────────────────────────
#         # CREATE SENIOR CELLS (2 per fellowship = 12 total)
#         # NOTE: UBA (fellowships[0]) is skipped here — handled by seed_uba_specific()
#         # ───────────────────────────────────────────────────────
        
#         senior_cells = []
#         senior_cl_count = 0
        
#         print()
#         for fellowship in fellowships[1:6]:  # fellowships[0] = UBA, seeded separately below
#             for j in range(2):
#                 division = chr(65 + j)  # A, B
#                 senior_cell = SeniorCell(
#                     name=f"{fellowship.name} - Division {division}",
#                     fellowship_id=fellowship.id
#                 )
#                 session.add(senior_cell)
#                 await session.flush()
#                 senior_cells.append(senior_cell)
                
#                 # Create senior cell leader
#                 senior_cl_count += 1
#                 senior_cl = User(
#                     phone=f"+237690300{senior_cl_count:03d}",
#                     name=f"Elder {chr(64 + senior_cl_count)} - {division}",
#                     pin_hash=hash_pin("123456"),
#                     role="senior_cell_leader",
#                     senior_cell_id=senior_cell.id,
#                     fellowship_id=fellowship.id,
#                     zone_id=zone_b_id,
#                     is_active=True
#                 )
#                 session.add(senior_cl)
#                 print(f"  ✅ Senior Cell: {senior_cell.name}")
        
#         await session.flush()
#         print(f"\n✅ {len(senior_cells)} Senior Cells + {senior_cl_count} Leaders created (non-UBA)\n")
        
#         # ───────────────────────────────────────────────────────
#         # CREATE CELLS (6 per senior cell = for non-UBA senior cells)
#         # ───────────────────────────────────────────────────────
        
#         cells = []
#         cell_leader_count = 0
#         meeting_days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]
        
#         for senior_cell in senior_cells:
#             for cell_num in range(1, 7):
#                 cell = Cell(
#                     name=f"Cell {cell_num} - {senior_cell.name[:30]}",
#                     senior_cell_id=senior_cell.id,
#                     default_meeting_day=meeting_days[cell_num - 1],
#                     meeting_time=None
#                 )
#                 session.add(cell)
#                 await session.flush()
#                 cells.append(cell)
                
#                 # Create cell leader
#                 cell_leader_count += 1
#                 cell_leader = User(
#                     phone=f"+237690400{cell_leader_count:03d}",
#                     name=f"Leader {cell_leader_count}",
#                     pin_hash=hash_pin("123456"),
#                     role="cell_leader",
#                     cell_id=cell.id,
#                     senior_cell_id=senior_cell.id,
#                     fellowship_id=senior_cell.fellowship_id,
#                     zone_id=zone_b_id,
#                     is_active=True
#                 )
#                 session.add(cell_leader)
        
#         await session.flush()
#         print(f"✅ {len(cells)} Cells + {cell_leader_count} Cell Leaders created (non-UBA)\n")

#         # ───────────────────────────────────────────────────────
#         # SEED UBA-SPECIFIC STRUCTURE
#         # ───────────────────────────────────────────────────────

#         await seed_uba_specific(session, zone_b_id)
        
#         # ───────────────────────────────────────────────────────
#         # CREATE SAMPLE REPORTS (30 non-UBA cells with reports)
#         # ───────────────────────────────────────────────────────
        
#         report_count = 0
        
#         for i, cell in enumerate(cells[:30]):
#             # Get cell leader
#             cell_leader = None
#             for user in session.identity_map.values():
#                 if isinstance(user, User) and user.cell_id == cell.id:
#                     cell_leader = user
#                     break
            
#             if cell_leader is None:
#                 continue
            
#             # Create report
#             meeting_date = date.today() - timedelta(days=date.today().weekday() + 1)
#             week_start = meeting_date - timedelta(days=meeting_date.weekday())
#             week_end = week_start + timedelta(days=6)
#             submission_deadline = datetime.combine(week_end, datetime.min.time()).replace(hour=9)
            
#             report = CellReport(
#                 cell_id=cell.id,
#                 submitted_by_id=cell_leader.id,
#                 meeting_date=meeting_date,
#                 week_start_date=week_start,
#                 week_end_date=week_end,
#                 actual_meeting_day="sunday",
#                 submission_deadline=submission_deadline,
#                 status="submitted",
#                 submitted_at=datetime.utcnow(),
#                 meeting_type="Bible Study",
#                 meeting_duration=90,
#                 total_attendance=20 + (i % 30),
#                 first_timers=i % 5,
#                 number_saved=i % 3,
#                 filled_holy_ghost=i % 2,
#                 new_members=i % 2,
#                 souls_retained=i % 4,
#                 souls_won=i % 3,
#                 souls_on_tracker=5 + (i % 10),
#                 finance_oblation=5000,
#                 finance_offerings=3000,
#                 finance_tithes=8000,
#                 finance_thanksgiving=2000,
#                 finance_seed=1000,
#                 finance_partnership=0,
#                 finance_first_fruits=0,
#                 finance_total=19000,
#                 testimonies=f"Amazing week with {i % 3} souls won!",
#                 challenges="None major",
#                 pastors_remarks="Excellent work"
#             )
#             session.add(report)
#             report_count += 1
        
#         await session.flush()
#         await session.commit()
        
#         print(f"\n✅ {report_count} Sample reports created\n")
        
#         uba_cell_count = len(UBA_SENIOR_CELLS) * 7
#         uba_sc_count = len(UBA_SENIOR_CELLS)

#         print("=" * 60)
#         print("🎉 DATABASE SEEDING COMPLETE!")
#         print("=" * 60)
#         print("\n📊 SUMMARY:")
#         print(f"  Zones:                1")
#         print(f"  Fellowships:          {len(fellowships)}")
#         print(f"  Senior Cells (non-UBA): {len(senior_cells)}")
#         print(f"  Senior Cells (UBA):     {uba_sc_count}")
#         print(f"  Cells (non-UBA):        {len(cells)}")
#         print(f"  Cells (UBA):            {uba_cell_count}")
#         print(f"  Sample Reports:         {report_count}")
        
#         print("\n📱 TEST CREDENTIALS:")
#         print(f"  System Admin:         +237690000000 / 123456")
#         print(f"  Zonal Admin:          +237690100001 / 123456")
#         print(f"  Fellowship Pastor:    +237690200000 / 123456")
#         print(f"  Senior Cell Leader:   +237690300001 / 123456")
#         print(f"  Cell Leader:          +237690400001 / 123456")
#         print(f"  UBA Senior CL:        +237690900901 / 123456  (General Assembly)")
#         print(f"  UBA Cell Leader:      +237690800901 / 123456  (General Assembly GA1)")
        
#         print("\n🔗 Test Login: http://localhost:8000/docs")
#         print("=" * 60)


# if __name__ == "__main__":
#     asyncio.run(seed_database())