import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from google.adk.sessions import (
    BaseSessionService,
    DatabaseSessionService,
    InMemorySessionService,
)

os.environ.setdefault("GOOGLE_API_KEY", "test-key")


@pytest.fixture
def sqlite_url(tmp_path: Path) -> str:
    return f"sqlite+aiosqlite:///{tmp_path}/sessions.db"


@pytest.fixture(params=["in_memory", "sqlite"])
async def session_service(
    request: pytest.FixtureRequest, sqlite_url: str
) -> AsyncIterator[BaseSessionService]:
    if request.param == "in_memory":
        yield InMemorySessionService()
        return
    service = DatabaseSessionService(db_url=sqlite_url)
    yield service
    await service.close()
