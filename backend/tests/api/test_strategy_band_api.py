"""GET /bids/strategy-band — 서비스 계층은 mock."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import strategy_band
from app.db.database import get_db

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def client():
    app = FastAPI()
    app.include_router(strategy_band.router)
    app.dependency_overrides[get_db] = lambda: MagicMock()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def test_계산_기록이_없으면_기본_밴드(client):
    with patch.object(strategy_band, "get_active_band_row", AsyncMock(return_value=None)):
        res = await client.get("/bids/strategy-band")

    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "default"
    assert body["low_ratio"] < body["target_ratio"] < body["high_ratio"]
    assert body["sample_bids"] is None


async def test_최신_계산_결과를_돌려준다(client):
    row = SimpleNamespace(
        low_ratio=-0.7083, high_ratio=-0.375, target_ratio=-0.5417,
        computed_at=datetime(2026, 12, 1, 4, tzinfo=timezone.utc), sample_bids=312,
        active_edge=1.27, center_edge=0.86,
    )
    with patch.object(strategy_band, "get_active_band_row", AsyncMock(return_value=row)):
        res = await client.get("/bids/strategy-band")

    body = res.json()
    assert body["source"] == "computed"
    assert body["target_ratio"] == -0.5417
    assert body["sample_bids"] == 312
    assert body["current_edge"] == 1.27
