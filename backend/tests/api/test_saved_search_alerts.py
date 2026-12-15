"""PATCH /preferences/searches/{id} — 저장검색 알림 토글 / 개인 규칙."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import preferences
from app.api.auth import get_current_user
from app.db.database import get_db

pytestmark = pytest.mark.asyncio

CREATED = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture
def user():
    return SimpleNamespace(user_id=uuid4())


@pytest.fixture
def search(user):
    return SimpleNamespace(
        search_id=uuid4(), user_id=user.user_id, search_name="조경", filters={"regions": ["경기"]},
        created_at=CREATED, alert_enabled=False, alert_enabled_at=None, alert_rules={},
    )


@pytest.fixture
def db(search):
    session = MagicMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = search
    session.execute = AsyncMock(return_value=result)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest_asyncio.fixture
async def client(db, user):
    app = FastAPI()
    app.include_router(preferences.router)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def test_enable_sets_enabled_at_and_rules(client, db, search):
    resp = await client.patch(
        f"/preferences/searches/{search.search_id}",
        json={"alert_enabled": True, "alert_rules": {"excludeDocKeywords": [" 사전조사 "]}},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["alert_enabled"] is True
    assert body["alert_enabled_at"] is not None
    assert body["alert_rules"]["excludeDocKeywords"] == ["사전조사"]
    assert search.alert_rules["excludeDocKeywords"] == ["사전조사"]
    db.commit.assert_awaited()


async def test_re_enabling_keeps_original_enabled_at(client, search):
    search.alert_enabled = True
    search.alert_enabled_at = CREATED

    await client.patch(f"/preferences/searches/{search.search_id}", json={"alert_enabled": True})

    assert search.alert_enabled_at == CREATED


async def test_disable_clears_enabled_at(client, search):
    search.alert_enabled = True
    search.alert_enabled_at = CREATED

    resp = await client.patch(f"/preferences/searches/{search.search_id}", json={"alert_enabled": False})

    assert resp.json()["alert_enabled"] is False
    assert search.alert_enabled_at is None


async def test_rules_only_update_keeps_toggle(client, search):
    await client.patch(
        f"/preferences/searches/{search.search_id}",
        json={"alert_rules": {"industryInclude": ["조경"]}},
    )
    assert search.alert_enabled is False
    assert search.alert_rules["industryInclude"] == ["조경"]


async def test_foreign_or_missing_search_is_404(client, db):
    db.execute.return_value.scalar_one_or_none.return_value = None
    resp = await client.patch(f"/preferences/searches/{uuid4()}", json={"alert_enabled": True})
    assert resp.status_code == 404
    db.commit.assert_not_awaited()


async def test_invalid_rules_are_422(client, db, search):
    resp = await client.patch(
        f"/preferences/searches/{search.search_id}", json={"alert_rules": {"nope": ["x"]}}
    )
    assert resp.status_code == 422
    db.commit.assert_not_awaited()


async def test_list_includes_alert_fields(client, db, search):
    db.execute.return_value.scalars.return_value.all.return_value = [search]
    resp = await client.get("/preferences/searches")
    [item] = resp.json()
    assert item["alert_enabled"] is False
    assert item["alert_rules"] == {}
