#!/usr/bin/env python3
"""Set up the super admin's login: their name, phone, a personal login code
and a one-time PIN, which they replace with their own at first sign-in.

There is one super admin account. Running this again issues a new login code
and one-time PIN for it, signs it out everywhere and clears any lock.

    python -m scripts.create_super_admin --name "Full Name" --phone +2376XXXXXXXX
    python -m scripts.create_super_admin --name "Full Name" --phone +2376XXXXXXXX --confirm

Without --confirm it only shows what would change. The code and PIN are
printed once, here, and stored nowhere else: sign in with them straight away.
"""

import argparse
import asyncio
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from auth import generate_pin, hash_pin  # noqa: E402
from database import AsyncSessionLocal, close_db  # noqa: E402
from models import User  # noqa: E402
from routers.admin import CODE_ALPHABET, code_in_use  # noqa: E402
from schemas import validate_phone_number  # noqa: E402


async def unique_code(session) -> str:
    for _ in range(20):
        code = "A" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(5))
        if not await code_in_use(session, code):
            return code
    raise SystemExit("Could not find a free login code; try again.")


async def main(name: str, phone: str, confirm: bool) -> None:
    try:
        phone = validate_phone_number(phone)
    except ValueError as exc:
        raise SystemExit(str(exc))
    async with AsyncSessionLocal() as session:
        admins = list((await session.execute(select(User).where(User.role == "system_admin"))).scalars())
        if len(admins) > 1:
            raise SystemExit(f"Found {len(admins)} super admin accounts; expected one. Nothing changed.")
        admin = admins[0] if admins else None

        taken = (await session.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
        if taken and (admin is None or taken.id != admin.id):
            raise SystemExit(f"{phone} already belongs to {taken.name} ({taken.role}). Use another number.")

        action = "Update the existing super admin" if admin else "Create the super admin"
        print(f"{action}: {name}, {phone}")
        if not confirm:
            print("Dry run. Add --confirm to apply.")
            return

        code, pin = await unique_code(session), generate_pin()
        if admin is None:
            admin = User(role="system_admin", is_active=True)
            session.add(admin)
        admin.name, admin.phone = name.strip(), phone
        admin.login_code = code
        admin.pin_hash = hash_pin(pin)
        admin.must_change_pin = True
        admin.is_active = True
        admin.failed_login_attempts = 0
        admin.locked_until = None
        admin.token_version = (admin.token_version or 0) + 1
        await session.commit()

    await close_db()
    print()
    print(f"  Login code:   {code}")
    print(f"  One-time PIN: {pin}")
    print()
    print("Sign in on the dashboard (/login) and choose your own PIN.")
    print("Then clear this terminal: the code and PIN are not shown again.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True)
    parser.add_argument("--phone", required=True)
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.name, args.phone, args.confirm))
