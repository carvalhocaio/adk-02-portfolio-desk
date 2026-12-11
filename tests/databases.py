import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import asyncpg
import pytest
from sqlalchemy.engine import make_url

POSTGRES_URL_ENV = "PORTFOLIO_DESK_TEST_POSTGRES_URL"
DATABASE_KINDS = ("sqlite", "postgres")


@asynccontextmanager
async def database_url(kind: str, tmp_path: Path) -> AsyncIterator[str]:
    if kind == "sqlite":
        yield f"sqlite+aiosqlite:///{tmp_path}/sessions.db"
        return
    admin_url = os.environ.get(POSTGRES_URL_ENV)
    if not admin_url:
        pytest.skip(f"{POSTGRES_URL_ENV} is not set")
    async with _throwaway_postgres(admin_url) as url:
        yield url


@asynccontextmanager
async def _throwaway_postgres(admin_url: str) -> AsyncIterator[str]:
    url = make_url(admin_url)
    name = f"portfolio_desk_test_{uuid4().hex}"
    admin = await asyncpg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False)
    )
    try:
        await admin.execute(f'CREATE DATABASE "{name}"')
        try:
            yield url.set(database=name).render_as_string(hide_password=False)
        finally:
            await admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
    finally:
        await admin.close()
