#!/usr/bin/env python3
"""
Export login codes and leader info for zones, fellowships, senior cells, and cells.

Writes CSV to `outputs/login_credentials.csv` with columns:
  unit_type,unit_id,unit_name,parent_type,parent_id,parent_name,leader_name,leader_phone,login_code,default_pin

Run:
  python scripts/export_login_credentials.py

Requires the app `DATABASE_URL` env var to be set (same as backend).
"""
import os
import csv
import asyncio
from pathlib import Path
from sqlalchemy import select

from database import AsyncSessionLocal
from models import Zone, Fellowship, SeniorCell, Cell, User


OUTPUT_DIR = Path("outputs")
OUTPUT_FILE = OUTPUT_DIR / "login_credentials.csv"
DEFAULT_PIN = "123456"


async def gather():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    async with AsyncSessionLocal() as session:
        rows = []

        # Zones
        res = await session.execute(select(Zone))
        zones = res.scalars().all()
        for z in zones:
            rows.append({
                'unit_type': 'zone',
                'unit_id': str(z.id),
                'unit_name': z.name,
                'parent_type': '',
                'parent_id': '',
                'parent_name': '',
                'leader_name': '',
                'leader_phone': '',
                'login_code': z.login_code or '',
                'default_pin': DEFAULT_PIN,
            })

        # Fellowships
        res = await session.execute(select(Fellowship))
        fellowships = res.scalars().all()
        for f in fellowships:
            pastor = None
            if f.pastor_id:
                pastor = await session.get(User, f.pastor_id)
            rows.append({
                'unit_type': 'fellowship',
                'unit_id': str(f.id),
                'unit_name': f.name,
                'parent_type': 'zone',
                'parent_id': str(f.zone_id) if f.zone_id else '',
                'parent_name': '',
                'leader_name': pastor.name if pastor else '',
                'leader_phone': pastor.phone if pastor else '',
                'login_code': f.login_code or '',
                'default_pin': DEFAULT_PIN,
            })

        # Senior Cells
        res = await session.execute(select(SeniorCell))
        scs = res.scalars().all()
        for sc in scs:
            leader = None
            if sc.leader_id:
                leader = await session.get(User, sc.leader_id)
            # parent fellowship name can be left empty to avoid extra joins
            rows.append({
                'unit_type': 'senior_cell',
                'unit_id': str(sc.id),
                'unit_name': sc.name,
                'parent_type': 'fellowship',
                'parent_id': str(sc.fellowship_id) if sc.fellowship_id else '',
                'parent_name': '',
                'leader_name': leader.name if leader else sc.leader_name or '',
                'leader_phone': leader.phone if leader else '',
                'login_code': sc.login_code or '',
                'default_pin': DEFAULT_PIN,
            })

        # Cells
        res = await session.execute(select(Cell))
        cells = res.scalars().all()
        for c in cells:
            leader = None
            if c.leader_id:
                leader = await session.get(User, c.leader_id)
            rows.append({
                'unit_type': 'cell',
                'unit_id': str(c.id),
                'unit_name': c.name,
                'parent_type': 'senior_cell',
                'parent_id': str(c.senior_cell_id) if c.senior_cell_id else '',
                'parent_name': '',
                'leader_name': leader.name if leader else c.leader_name or '',
                'leader_phone': leader.phone if leader else '',
                'login_code': c.login_code or '',
                'default_pin': DEFAULT_PIN,
            })

        # Users with explicit login_code (leaders assigned at user-level)
        res = await session.execute(select(User))
        users = res.scalars().all()
        for u in users:
            if u.login_code:
                rows.append({
                    'unit_type': 'user',
                    'unit_id': str(u.id),
                    'unit_name': u.name,
                    'parent_type': u.role,
                    'parent_id': '',
                    'parent_name': '',
                    'leader_name': u.name,
                    'leader_phone': u.phone,
                    'login_code': u.login_code or '',
                    'default_pin': DEFAULT_PIN,
                })

        # Write CSV
        fieldnames = ['unit_type','unit_id','unit_name','parent_type','parent_id','parent_name','leader_name','leader_phone','login_code','default_pin']
        with OUTPUT_FILE.open('w', newline='', encoding='utf-8') as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for r in rows:
                writer.writerow(r)

    print(f'Wrote {len(rows)} rows to {OUTPUT_FILE}')


def main():
    asyncio.run(gather())


if __name__ == '__main__':
    main()
