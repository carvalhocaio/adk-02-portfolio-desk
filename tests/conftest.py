import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from google.adk.sessions import (
    BaseSessionService,
    DatabaseSessionService,
    InMemorySessionService,
)

from tests import databases

os.environ.setdefault("GOOGLE_API_KEY", "test-key")


@pytest.fixture(params=databases.DATABASE_KINDS)
async def database_url(
    request: pytest.FixtureRequest, tmp_path: Path
) -> AsyncIterator[str]:
    async with databases.database_url(request.param, tmp_path) as url:
        yield url


@pytest.fixture(params=("in_memory", *databases.DATABASE_KINDS))
async def session_service(
    request: pytest.FixtureRequest, tmp_path: Path
) -> AsyncIterator[BaseSessionService]:
    if request.param == "in_memory":
        yield InMemorySessionService()
        return
    async with databases.database_url(request.param, tmp_path) as url:
        service = DatabaseSessionService(db_url=url)
        yield service
        await service.close()
