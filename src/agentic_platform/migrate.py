from __future__ import annotations

import asyncio
import os
from pathlib import Path

import asyncpg
from procrastinate.schema import SchemaManager
from sqlalchemy.engine import make_url

from .settings import Settings

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


async def apply_migrations(database_url: str, migrations_dir: Path) -> list[str]:
    url = make_url(database_url)
    if not url.drivername.startswith("postgresql"):
        raise RuntimeError("platform migrations require a PostgreSQL database URL")
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    files = sorted(path for path in migrations_dir.glob("*.sql") if path.is_file())

    connection = await asyncpg.connect(dsn)
    try:
        await connection.execute(
            """
            CREATE TABLE IF NOT EXISTS platform_schema_migrations (
                version text PRIMARY KEY,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
            """
        )
        applied = {
            row["version"]
            for row in await connection.fetch("SELECT version FROM platform_schema_migrations")
        }
        newly_applied: list[str] = []
        for path in files:
            if path.name in applied:
                continue
            sql = path.read_text(encoding="utf-8")
            async with connection.transaction():
                await connection.execute(sql)
                await connection.execute(
                    "INSERT INTO platform_schema_migrations (version) VALUES ($1)",
                    path.name,
                )
            newly_applied.append(path.name)
        if await connection.fetchval("SELECT to_regclass('procrastinate_jobs')") is None:
            async with connection.transaction():
                await connection.execute(SchemaManager.get_schema())
            newly_applied.append("procrastinate-3.12-initial")
        return newly_applied
    finally:
        await connection.close()


async def main() -> None:
    settings = Settings.from_env()
    directory = Path(os.environ.get("AGENTIC_MIGRATIONS_DIR", MIGRATIONS_DIR))
    applied = await apply_migrations(settings.database_url, directory)
    if applied:
        print("Applied migrations: " + ", ".join(applied))
    else:
        print("No pending migrations.")


if __name__ == "__main__":
    asyncio.run(main())
