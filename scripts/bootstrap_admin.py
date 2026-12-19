from __future__ import annotations

import asyncio
import getpass
import os
import sys

from sqlalchemy import select, text

from cortexx_core.identity_api import _hash_password, _normalize_email
from cortexx_core.persistence.postgres import User, make_engine, make_session_factory


ADVISORY_LOCK_ID = 731904218


async def create_first_admin(email: str, password: str) -> None:
    database_url = os.getenv("DATABASE_URL", "")
    if not database_url.startswith(("postgresql://", "postgresql+asyncpg://", "postgres://")):
        raise RuntimeError("Admin bootstrap requires PostgreSQL DATABASE_URL")

    engine = make_engine(database_url)
    factory = make_session_factory(engine)
    try:
        async with factory() as session:
            async with session.begin():
                # Serialize concurrent bootstrap attempts before checking for an admin.
                await session.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": ADVISORY_LOCK_ID})
                existing = await session.scalar(
                    select(User.id).where(User.role == "admin").limit(1)
                )
                if existing is not None:
                    raise RuntimeError("An administrator already exists; bootstrap is permanently closed")

                user = User(
                    email=_normalize_email(email),
                    display_name="Administrator",
                    password_hash=_hash_password(password),
                    role="admin",
                    is_active=True,
                )
                session.add(user)
                await session.flush()
    finally:
        await engine.dispose()


def main() -> int:
    email = input("Initial administrator email: ").strip()
    password = getpass.getpass("Initial administrator password (12+ characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 2
    try:
        asyncio.run(create_first_admin(email, password))
    except Exception as exc:
        print(f"Admin bootstrap failed: {exc}", file=sys.stderr)
        return 1
    print("Initial administrator created. Remove bootstrap access to the runtime environment.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
