"""/alerts/* 조회 API (X-API-Key) — 서비스 계층은 mock."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import alerts
from app.api.api_key_auth import get_api_key_user
from app.db.database import get_db
from app.schemas.alert import BidSummary, DeadlineAlert

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _reset_limiter():
    alerts.alerts_rate_limiter.reset()
    yield
    alerts.alerts_rate_limiter.reset()


@pytest.fixture
def user():
    return SimpleNamespace(user_id=uuid4())


@pytest.fixture
def app(user):
    application = FastAPI()
    application.include_router(alerts.router)
    application.dependency_overrides[get_api_key_user] = lambda: user
    application.dependency_overrides[get_db] = lambda: MagicMock()
    yield application
    application.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


def _summary(no="R1"):
    return BidSummary(bid_ntce_no=no, bid_ntce_ord="000", bid_ntce_nm="공고")


class TestDeadlines:
    async def test_defaults_to_today_kst(self, client, user):
        with patch.object(alerts, "list_deadline_alerts", AsyncMock(return_value=[])) as svc, \
             patch.object(alerts, "now_kst_strs", return_value=("202612150800", "20261215")):
            resp = await client.get("/alerts/deadlines")

        assert resp.status_code == 200
        assert resp.json() == {"date": "20261215", "items": []}
        _, uid, date, now = svc.await_args.args
        assert (uid, date, now) == (user.user_id, "20261215", "202612150800")

    async def test_returns_items(self, client):
        item = DeadlineAlert(d_day=1, bookmark_id=uuid4(), notes=None, bid=_summary())
        with patch.object(alerts, "list_deadline_alerts", AsyncMock(return_value=[item])):
            resp = await client.get("/alerts/deadlines", params={"date": "20261216"})

        assert resp.status_code == 200
        body = resp.json()
        assert body["date"] == "20261216"
        assert body["items"][0]["d_day"] == 1
        assert body["items"][0]["bid"]["bid_ntce_no"] == "R1"

    @pytest.mark.parametrize("bad", ["2026-12-16", "202612", "abcdefgh", "20261340"])
    async def test_rejects_bad_date(self, client, bad):
        with patch.object(alerts, "list_deadline_alerts", AsyncMock(return_value=[])) as svc:
            resp = await client.get("/alerts/deadlines", params={"date": bad})
        assert resp.status_code == 422
        svc.assert_not_awaited()


class TestRateLimit:
    async def test_429_after_limit(self, client):
        with patch.object(alerts, "list_deadline_alerts", AsyncMock(return_value=[])):
            for _ in range(alerts.ALERTS_RATE_LIMIT):
                assert (await client.get("/alerts/deadlines")).status_code == 200
            resp = await client.get("/alerts/deadlines")
        assert resp.status_code == 429


class TestOpeningResults:
    async def test_defaults_since_to_24h_and_returns_cursor(self, client, user):
        svc = AsyncMock(return_value=([], None, False))
        with patch.object(alerts, "list_opening_result_alerts", svc):
            resp = await client.get("/alerts/opening-results")

        assert resp.status_code == 200
        assert resp.json() == {"items": [], "next_cursor": None, "has_more": False}
        kwargs = svc.await_args.kwargs
        assert kwargs["after"] is None
        assert kwargs["limit"] == alerts.DEFAULT_PAGE_LIMIT
        assert 23.9 < (kwargs["now"] - kwargs["since"]).total_seconds() / 3600 <= 24

    async def test_passes_cursor_and_limit(self, client):
        svc = AsyncMock(return_value=([], "next", True))
        with patch.object(alerts, "list_opening_result_alerts", svc):
            resp = await client.get("/alerts/opening-results", params={"cursor": "abc", "limit": 5})

        assert resp.json()["next_cursor"] == "next"
        assert resp.json()["has_more"] is True
        assert svc.await_args.kwargs["after"] == "abc"
        assert svc.await_args.kwargs["limit"] == 5

    async def test_since_older_than_max_lookback_is_clamped(self, client):
        svc = AsyncMock(return_value=([], None, False))
        with patch.object(alerts, "list_opening_result_alerts", svc):
            await client.get("/alerts/opening-results", params={"since": "2020-01-01T00:00:00+09:00"})

        kwargs = svc.await_args.kwargs
        assert (kwargs["now"] - kwargs["since"]).days == alerts.MAX_LOOKBACK_DAYS

    async def test_bad_cursor_is_422(self, client):
        svc = AsyncMock(side_effect=ValueError("invalid cursor"))
        with patch.object(alerts, "list_opening_result_alerts", svc):
            resp = await client.get("/alerts/opening-results", params={"cursor": "zzz"})
        assert resp.status_code == 422

    @pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 201}, {"since": "yesterday"}])
    async def test_validates_params(self, client, params):
        resp = await client.get("/alerts/opening-results", params=params)
        assert resp.status_code == 422


class TestNewBids:
    async def test_defaults_and_response(self, client, user):
        svc = AsyncMock(return_value=([], None, False))
        with patch.object(alerts, "list_new_bid_alerts", svc):
            resp = await client.get("/alerts/new-bids")

        assert resp.status_code == 200
        assert resp.json() == {"items": [], "next_cursor": None, "has_more": False}
        _, uid = svc.await_args.args
        assert uid == user.user_id
        kwargs = svc.await_args.kwargs
        assert kwargs["after"] is None and kwargs["limit"] == alerts.DEFAULT_PAGE_LIMIT

    async def test_bad_cursor_is_422(self, client):
        with patch.object(alerts, "list_new_bid_alerts", AsyncMock(side_effect=ValueError("bad"))):
            resp = await client.get("/alerts/new-bids", params={"cursor": "zzz"})
        assert resp.status_code == 422
