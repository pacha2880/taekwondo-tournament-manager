import asyncio
from collections import Counter

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import database
from app.database import Base
from app.main import app

REQUESTS_OF_A_PAGE_WITH_MANY_BRACKETS = 120
SECONDS_UNTIL_THE_POOL_GIVES_UP = 2


@pytest.fixture()
def database_with_the_default_pool(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path}/burst.db",
        connect_args={"check_same_thread": False},
        pool_timeout=SECONDS_UNTIL_THE_POOL_GIVES_UP,
    )
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(autocommit=False, autoflush=False, bind=engine))
    yield engine
    engine.dispose()


async def _status_codes_of_requests_at_once(path: str, count: int) -> Counter:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        responses = await asyncio.gather(*(http.get(path) for _ in range(count)))
    return Counter(response.status_code for response in responses)


def test_a_burst_larger_than_the_pool_and_the_threads_is_answered_whole(database_with_the_default_pool):
    codes = asyncio.run(_status_codes_of_requests_at_once("/api/v1/clubs", REQUESTS_OF_A_PAGE_WITH_MANY_BRACKETS))

    assert codes == {200: REQUESTS_OF_A_PAGE_WITH_MANY_BRACKETS}
