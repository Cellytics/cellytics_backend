"""
Seed Script for BLW Cell Track Database
Populates Zone B (Cameroon) with realistic test data
Run once: python seed_database.py
"""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import text, select
from datetime import datetime, date, timedelta
import os
from dotenv import load_dotenv

# Import your models
from database import ASYNC_DATABASE_URL
from models import Base, Zone, Fellowship, SeniorCell, Cell, User, CellReport
from auth import hash_pin

load_dotenv()

# Setup async session
engine = create_async_engine(ASYNC_DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# ═══════════════════════════════════════════════════════════
# UBA-SPECIFIC DATA
# ═══════════════════════════════════════════════════════════

# Cell naming convention:
#   If a senior cell has a short abbreviation → use it as a prefix:
#       "General Assembly" → "General Assembly GA1", "General Assembly GA2", ...
#       "Prolific Overcomers" → "Prolific Overcomers PO1", ...
#       "Phronetic Overcomers" → "Phronetic Overcomers PhO1", ...
#   If no distinct abbreviation (name IS the prefix) → just use a number:
#       "Zoe"      → "Zoe 1", "Zoe 2", ..., "Zoe 7"
#       "Mimshack" → "Mimshack 1", "Mimshack 2", ..., "Mimshack 7"

UBA_SENIOR_CELLS = [
    "General Assembly",
    "Zoe",
    "Mimshack",
    "Prolific Overcomers",
    "Phronetic Overcomers",
]

# Maps senior cell name → prefix used in child cell names.
# None means the cell is numbered with a plain space: "Zoe 1", "Mimshack 1", etc.
UBA_CELL_PREFIX = {
    "General Assembly":    "GA",   # → "General Assembly GA1"
    "Zoe":                 None,   # → "Zoe 1"
    "Mimshack":            None,   # → "Mimshack 1"
    "Prolific Overcomers": "PO",   # → "Prolific Overcomers PO1"
    "Phronetic Overcomers":"PhO",  # → "Phronetic Overcomers PhO1"
}

# Number of cells per senior cell (change here to apply everywhere)
UBA_CELLS_PER_SENIOR = 7


def _uba_cell_name(sc_name: str, cell_num: int) -> str:
    """
    Build the display name for a UBA cell.

    Examples
    --------
    _uba_cell_name("General Assembly", 1)    → "General Assembly GA1"
    _uba_cell_name("Zoe", 3)                 → "Zoe 3"
    _uba_cell_name("Mimshack", 5)            → "Mimshack 5"
    _uba_cell_name("Prolific Overcomers", 2) → "Prolific Overcomers PO2"
    _uba_cell_name("Phronetic Overcomers", 7)→ "Phronetic Overcomers PhO7"
    """
    prefix = UBA_CELL_PREFIX[sc_name]
    if prefix is None:
        # Plain numbered: "Zoe 1", "Mimshack 3", etc.
        return f"{sc_name} {cell_num}"
    else:
        # Abbreviated: "General Assembly GA1", "Prolific Overcomers PO2", etc.
        return f"{sc_name} {prefix}{cell_num}"


async def seed_uba_specific(session: AsyncSession, zone_b_id: int):
    """
    Find BLW University of Bamenda fellowship and replace its senior cells / cells
    with the exact structure specified. Does NOT touch any other fellowship.

    Senior cells  : General Assembly, Zoe, Mimshack, Prolific Overcomers, Phronetic Overcomers
    Cells per SC  : 7  (UBA_CELLS_PER_SENIOR)
    Naming examples
        General Assembly  → General Assembly GA1 … General Assembly GA7
        Zoe               → Zoe 1 … Zoe 7
        Mimshack          → Mimshack 1 … Mimshack 7
        Prolific Overcomers  → Prolific Overcomers PO1 … Prolific Overcomers PO7
        Phronetic Overcomers → Phronetic Overcomers PhO1 … Phronetic Overcomers PhO7
    """

    print("\n🎯 Seeding UBA-specific structure...\n")

    # ── Find UBA fellowship ─────────────────────────────────
    result = await session.execute(
        select(Fellowship).where(Fellowship.name == "BLW University Of Bamenda")
    )
    uba = result.scalar_one_or_none()

    if uba is None:
        print("❌ BLW University Of Bamenda fellowship not found. Aborting UBA seed.")
        return

    print(f"✅ Found fellowship: {uba.name} (id={uba.id})")

    # ── Wipe existing UBA senior cells (cascades to cells & users) ──
    existing_sc_res = await session.execute(
        select(SeniorCell).where(SeniorCell.fellowship_id == uba.id)
    )
    for sc in existing_sc_res.scalars().all():
        cells_res = await session.execute(
            select(Cell).where(Cell.senior_cell_id == sc.id)
        )
        for cell in cells_res.scalars().all():
            await session.execute(
                text("DELETE FROM users WHERE cell_id = :cid"), {"cid": cell.id}
            )
            await session.execute(
                text("DELETE FROM cell_reports WHERE cell_id = :cid"), {"cid": cell.id}
            )
            await session.delete(cell)

        await session.execute(
            text("DELETE FROM users WHERE senior_cell_id = :scid"), {"scid": sc.id}
        )
        await session.delete(sc)

    await session.flush()
    print("🗑️  Cleared old UBA senior cells, cells, and their leaders\n")

    # ── Phone counters — 900-series avoids collision with generic seed ──
    # Generic seed:  senior CLs → +237690300001..012
    #                cell leaders → +237690400001..072
    # UBA senior CLs → +2376909{900xx}   e.g. +237690900901
    # UBA cell leaders → +2376908{900xx} e.g. +237690800901
    sc_leader_counter = 900
    cell_leader_counter = 900

    meeting_days = ["monday", "tuesday", "wednesday", "thursday",
                    "friday", "saturday", "sunday"]

    for sc_name in UBA_SENIOR_CELLS:

        # ── Create senior cell ──────────────────────────────
        senior_cell = SeniorCell(
            name=sc_name,
            fellowship_id=uba.id,
        )
        session.add(senior_cell)
        await session.flush()

        # ── Create senior cell leader ───────────────────────
        sc_leader_counter += 1
        sc_leader = User(
            phone=f"+237690900{sc_leader_counter}",
            name=f"Elder - {sc_name}",
            pin_hash=hash_pin("123456"),
            role="senior_cell_leader",
            senior_cell_id=senior_cell.id,
            fellowship_id=uba.id,
            zone_id=zone_b_id,
            is_active=True,
        )
        session.add(sc_leader)
        await session.flush()

        print(f"  ✅ Senior Cell : {sc_name}  (leader phone: {sc_leader.phone})")

        # ── Create cells ────────────────────────────────────
        for cell_num in range(1, UBA_CELLS_PER_SENIOR + 1):
            cell_name = _uba_cell_name(sc_name, cell_num)

            cell = Cell(
                name=cell_name,
                senior_cell_id=senior_cell.id,
                default_meeting_day=meeting_days[(cell_num - 1) % len(meeting_days)],
                meeting_time=None,
            )
            session.add(cell)
            await session.flush()

            cell_leader_counter += 1
            cell_leader = User(
                phone=f"+237690800{cell_leader_counter}",
                name=f"Leader - {cell_name}",
                pin_hash=hash_pin("123456"),
                role="cell_leader",
                cell_id=cell.id,
                senior_cell_id=senior_cell.id,
                fellowship_id=uba.id,
                zone_id=zone_b_id,
                is_active=True,
            )
            session.add(cell_leader)
            print(f"      ✅ {cell_name}  (phone: {cell_leader.phone})")

        await session.flush()

    await session.flush()

    total_cells = len(UBA_SENIOR_CELLS) * UBA_CELLS_PER_SENIOR
    print(f"\n✅ UBA structure seeded:")
    print(f"   Senior Cells  : {len(UBA_SENIOR_CELLS)}")
    print(f"   Cells         : {total_cells}")
    print(f"   Leaders total : {len(UBA_SENIOR_CELLS) + total_cells}")


async def seed_database():
    """Populate database with test data"""
    
    # ═══════════════════════════════════════════════════════════
    # STEP 1: DROP ALL TABLES (HANDLE CIRCULAR DEPS)
    # ═══════════════════════════════════════════════════════════
    
    async with engine.begin() as conn:
        print("🗑️  Dropping existing tables...")
        
        # Drop in reverse order of dependencies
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
        # CREATE FELLOWSHIPS (9 total)
        # ───────────────────────────────────────────────────────
        
        fellowships_data = [
            ("BLW University Of Bamenda", "Bambili, North West Region"),
            ("BLW National Polytechnic Yaounde", "Yaounde, Center Region"),
            ("BLW Siantou", "Yaounde, Center Region"),
            ("BLW University Of Dschang", "Dschang, West Region"),
            ("BLW National Polytechnic Bamenda", "Bamenda, North West Region"),
            ("CAR Mission", "Bangui, Central African Republic"),
            ("Equatorial Guinea", "Malabo, Equatorial Guinea"),
            ("Sao Tome Fellowship", "Sao Tome, Sao Tome & Principe"),
            ("Libreville Extension", "Libreville, Gabon"),
        ]
        
        fellowships = []
        for i, (name, location) in enumerate(fellowships_data):
            fellowship = Fellowship(
                name=name,
                location=location,
                zone_id=zone_b_id
            )
            session.add(fellowship)
            await session.flush()
            fellowships.append(fellowship)
            print(f"  ✅ Fellowship {i+1}: {name}")
        
        # ───────────────────────────────────────────────────────
        # CREATE FELLOWSHIP PASTORS (1 per fellowship)
        # ───────────────────────────────────────────────────────
        
        pastor_names = [
            "Pastor Stanley N",
            "Pastor Nelson Yembe",
            "Pastor David Siantou",
            "Pastor Grace Dschang",
            "Pastor Njini Rabiatu",
            "Pastor Che Titus",
            "Pastor Emmanuel Kevin",
            "Pastor Rebecca Sao Tome",
            "Pastor Michael Congo",
        ]
        
        print()
        for i, (fellowship, pastor_name) in enumerate(zip(fellowships, pastor_names)):
            pastor = User(
                phone=f"+237690200{i:03d}",
                name=pastor_name,
                pin_hash=hash_pin("123456"),
                role="fellowship_pastor",
                fellowship_id=fellowship.id,
                zone_id=zone_b_id,
                is_active=True
            )
            session.add(pastor)
            print(f"  ✅ Pastor: {pastor_name}")
        
        await session.flush()
        
        # ───────────────────────────────────────────────────────
        # CREATE SENIOR CELLS (2 per fellowship = 12 total)
        # NOTE: UBA (fellowships[0]) is skipped here — handled by seed_uba_specific()
        # ───────────────────────────────────────────────────────
        
        senior_cells = []
        senior_cl_count = 0
        
        print()
        for fellowship in fellowships[1:6]:  # fellowships[0] = UBA, seeded separately below
            for j in range(2):
                division = chr(65 + j)  # A, B
                senior_cell = SeniorCell(
                    name=f"{fellowship.name} - Division {division}",
                    fellowship_id=fellowship.id
                )
                session.add(senior_cell)
                await session.flush()
                senior_cells.append(senior_cell)
                
                # Create senior cell leader
                senior_cl_count += 1
                senior_cl = User(
                    phone=f"+237690300{senior_cl_count:03d}",
                    name=f"Elder {chr(64 + senior_cl_count)} - {division}",
                    pin_hash=hash_pin("123456"),
                    role="senior_cell_leader",
                    senior_cell_id=senior_cell.id,
                    fellowship_id=fellowship.id,
                    zone_id=zone_b_id,
                    is_active=True
                )
                session.add(senior_cl)
                print(f"  ✅ Senior Cell: {senior_cell.name}")
        
        await session.flush()
        print(f"\n✅ {len(senior_cells)} Senior Cells + {senior_cl_count} Leaders created (non-UBA)\n")
        
        # ───────────────────────────────────────────────────────
        # CREATE CELLS (6 per senior cell = for non-UBA senior cells)
        # ───────────────────────────────────────────────────────
        
        cells = []
        cell_leader_count = 0
        meeting_days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]
        
        for senior_cell in senior_cells:
            for cell_num in range(1, 7):
                cell = Cell(
                    name=f"Cell {cell_num} - {senior_cell.name[:30]}",
                    senior_cell_id=senior_cell.id,
                    default_meeting_day=meeting_days[cell_num - 1],
                    meeting_time=None
                )
                session.add(cell)
                await session.flush()
                cells.append(cell)
                
                # Create cell leader
                cell_leader_count += 1
                cell_leader = User(
                    phone=f"+237690400{cell_leader_count:03d}",
                    name=f"Leader {cell_leader_count}",
                    pin_hash=hash_pin("123456"),
                    role="cell_leader",
                    cell_id=cell.id,
                    senior_cell_id=senior_cell.id,
                    fellowship_id=senior_cell.fellowship_id,
                    zone_id=zone_b_id,
                    is_active=True
                )
                session.add(cell_leader)
        
        await session.flush()
        print(f"✅ {len(cells)} Cells + {cell_leader_count} Cell Leaders created (non-UBA)\n")

        # ───────────────────────────────────────────────────────
        # SEED UBA-SPECIFIC STRUCTURE
        # ───────────────────────────────────────────────────────

        await seed_uba_specific(session, zone_b_id)
        
        # ───────────────────────────────────────────────────────
        # CREATE SAMPLE REPORTS (30 non-UBA cells with reports)
        # ───────────────────────────────────────────────────────
        
        report_count = 0
        
        for i, cell in enumerate(cells[:30]):
            # Get cell leader
            cell_leader = None
            for user in session.identity_map.values():
                if isinstance(user, User) and user.cell_id == cell.id:
                    cell_leader = user
                    break
            
            if cell_leader is None:
                continue
            
            # Create report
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
        
        uba_cell_count = len(UBA_SENIOR_CELLS) * 7
        uba_sc_count = len(UBA_SENIOR_CELLS)

        print("=" * 60)
        print("🎉 DATABASE SEEDING COMPLETE!")
        print("=" * 60)
        print("\n📊 SUMMARY:")
        print(f"  Zones:                1")
        print(f"  Fellowships:          {len(fellowships)}")
        print(f"  Senior Cells (non-UBA): {len(senior_cells)}")
        print(f"  Senior Cells (UBA):     {uba_sc_count}")
        print(f"  Cells (non-UBA):        {len(cells)}")
        print(f"  Cells (UBA):            {uba_cell_count}")
        print(f"  Sample Reports:         {report_count}")
        
        print("\n📱 TEST CREDENTIALS:")
        print(f"  System Admin:         +237690000000 / 123456")
        print(f"  Zonal Admin:          +237690100001 / 123456")
        print(f"  Fellowship Pastor:    +237690200000 / 123456")
        print(f"  Senior Cell Leader:   +237690300001 / 123456")
        print(f"  Cell Leader:          +237690400001 / 123456")
        print(f"  UBA Senior CL:        +237690900901 / 123456  (General Assembly)")
        print(f"  UBA Cell Leader:      +237690800901 / 123456  (General Assembly GA1)")
        
        print("\n🔗 Test Login: http://localhost:8000/docs")
        print("=" * 60)


if __name__ == "__main__":
    asyncio.run(seed_database())