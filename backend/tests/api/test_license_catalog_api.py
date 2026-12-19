"""GET /bids/license-catalog — 검색 폼 업종 자동완성용 목록."""
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import bids
from app.api.auth import get_current_user
from app.db.database import get_db
from app.schemas.bid import LicenseCatalogEntry
from app.services import license_catalog


@pytest.fixture
def app():
    application = FastAPI()
    application.include_router(bids.router)
    application.dependency_overrides[get_current_user] = lambda: MagicMock()
    application.dependency_overrides[get_db] = lambda: MagicMock()
    yield application
    application.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_returns_cached_catalog(client):
    entry = LicenseCatalogEntry(nm="조경식재ㆍ시설물공사업", code="4993",
                                mfrcFlds=["조경시설물설치공사", "조경식재공사"], cnt=12)
    license_catalog.set_catalog(license_catalog.LicenseCatalog(entries=[entry], names=frozenset({entry.nm})))

    res = await client.get("/bids/license-catalog")

    assert res.status_code == 200
    assert res.json() == {"items": [entry.model_dump()]}


@pytest.mark.asyncio
async def test_requires_login():
    application = FastAPI()
    application.include_router(bids.router)
    application.dependency_overrides[get_db] = lambda: MagicMock()
    async with AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as ac:
        res = await ac.get("/bids/license-catalog")

    assert res.status_code in (401, 403)
