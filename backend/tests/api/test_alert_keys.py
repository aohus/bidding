"""/alerts/keys (개인 API 키 발급·조회·폐기) 와 X-API-Key 인증 테스트."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from app.api import alert_keys
from app.api.api_key_auth import get_api_key_user
from app.api.auth import get_current_user
from app.core.api_keys import generate_api_key, hash_api_key
from app.db.database import get_db
from app.models.user import UserApiKey

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _reset_failed_auth_limiter():
    from app.api import api_key_auth

    api_key_auth.failed_auth_limiter.reset()
    yield
    api_key_auth.failed_auth_limiter.reset()


def _result(scalar=None, scalars=None, first=None):
    result = MagicMock()
    result.scalar_one_or_none.return_value = scalar
    result.scalar_one.return_value = scalar
    result.scalars.return_value.all.return_value = scalars or []
    result.first.return_value = first
    return result


@pytest.fixture
def user():
    return SimpleNamespace(user_id=uuid4(), username="tester")


@pytest.fixture
def db():
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    return session


@pytest.fixture
def app(db, user):
    application = FastAPI()
    application.include_router(alert_keys.router)

    @application.get("/whoami")
    async def whoami(current=Depends(get_api_key_user)):
        return {"user_id": str(current.user_id)}

    application.dependency_overrides[get_current_user] = lambda: user
    application.dependency_overrides[get_db] = lambda: db
    yield application
    application.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


def _key_row(user, **kw):
    base = dict(
        key_id=uuid4(),
        user_id=user.user_id,
        name="home-server",
        key_prefix="bk_abcdef",
        key_hash="h" * 64,
        created_at=datetime(2026, 12, 15, tzinfo=timezone.utc),
        last_used_at=None,
        revoked_at=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


class TestCreateKey:
    async def test_returns_plain_key_once_and_stores_only_hash(self, client, db, user):
        db.execute.return_value = _result(scalar=0)  # 활성 키 개수

        async def _refresh(obj):
            obj.key_id = uuid4()
            obj.created_at = datetime(2026, 12, 15, tzinfo=timezone.utc)

        db.refresh.side_effect = _refresh

        resp = await client.post("/alerts/keys", json={"name": "home-server"})

        assert resp.status_code == 201
        body = resp.json()
        assert body["key"].startswith("bk_")
        assert body["key_prefix"] == body["key"][: len(body["key_prefix"])]
        stored = db.add.call_args.args[0]
        assert isinstance(stored, UserApiKey)
        assert stored.user_id == user.user_id
        assert stored.key_hash == hash_api_key(body["key"])
        assert body["key"] not in vars(stored).values()
        db.commit.assert_awaited()

    async def test_rejects_when_active_key_limit_reached(self, client, db):
        db.execute.return_value = _result(scalar=alert_keys.MAX_ACTIVE_KEYS_PER_USER)

        resp = await client.post("/alerts/keys", json={"name": "one-more"})

        assert resp.status_code == 409
        db.add.assert_not_called()

    @pytest.mark.parametrize("name", ["", "   ", "x" * 51])
    async def test_validates_name(self, client, db, name):
        resp = await client.post("/alerts/keys", json={"name": name})
        assert resp.status_code == 422
        db.add.assert_not_called()


class TestListKeys:
    async def test_lists_without_secret(self, client, db, user):
        db.execute.return_value = _result(scalars=[_key_row(user)])

        resp = await client.get("/alerts/keys")

        assert resp.status_code == 200
        [item] = resp.json()
        assert item["name"] == "home-server"
        assert item["key_prefix"] == "bk_abcdef"
        assert "key" not in item and "key_hash" not in item


class TestRevokeKey:
    async def test_revokes_own_key(self, client, db, user):
        row = _key_row(user)
        db.execute.return_value = _result(scalar=row)

        resp = await client.delete(f"/alerts/keys/{row.key_id}")

        assert resp.status_code == 204
        assert row.revoked_at is not None
        db.commit.assert_awaited()

    async def test_unknown_or_foreign_key_is_404(self, client, db):
        db.execute.return_value = _result(scalar=None)

        resp = await client.delete(f"/alerts/keys/{uuid4()}")

        assert resp.status_code == 404
        db.commit.assert_not_awaited()

    async def test_invalid_uuid_is_422(self, client):
        resp = await client.delete("/alerts/keys/not-a-uuid")
        assert resp.status_code == 422


class TestApiKeyAuth:
    async def test_missing_header_is_401(self, client):
        resp = await client.get("/whoami")
        assert resp.status_code == 401

    async def test_malformed_key_is_401_without_db_lookup(self, client, db):
        resp = await client.get("/whoami", headers={"X-API-Key": "nope"})
        assert resp.status_code == 401
        db.execute.assert_not_awaited()

    async def test_unknown_or_revoked_key_is_401(self, client, db):
        db.execute.return_value = _result(first=None)
        plain, _, _ = generate_api_key()

        resp = await client.get("/whoami", headers={"X-API-Key": plain})

        assert resp.status_code == 401

    async def test_valid_key_resolves_user_and_touches_last_used(self, client, db, user):
        plain, _, _ = generate_api_key()
        key_row = _key_row(user, key_hash=hash_api_key(plain))
        db.execute.return_value = _result(first=(key_row, user))

        resp = await client.get("/whoami", headers={"X-API-Key": plain})

        assert resp.status_code == 200
        assert resp.json() == {"user_id": str(user.user_id)}
        assert key_row.last_used_at is not None
        db.commit.assert_awaited()
        # 조회 쿼리는 해시로만 찾는다 (평문 키는 바인드 파라미터에 없음)
        stmt = db.execute.await_args_list[0].args[0]
        params = stmt.compile().params
        assert hash_api_key(plain) in params.values()
        assert plain not in params.values()


class TestLastUsedThrottle:
    async def test_recent_use_does_not_write(self, client, db, user):
        plain, _, _ = generate_api_key()
        recent = datetime.now(timezone.utc)
        key_row = _key_row(user, key_hash=hash_api_key(plain), last_used_at=recent)
        db.execute.return_value = _result(first=(key_row, user))

        resp = await client.get("/whoami", headers={"X-API-Key": plain})

        assert resp.status_code == 200
        assert key_row.last_used_at == recent
        db.commit.assert_not_awaited()


class TestFailedAuthThrottle:
    async def test_saturated_failures_short_circuit_before_db(self, client, db, monkeypatch):
        from app.api import api_key_auth

        monkeypatch.setattr(api_key_auth, "failed_auth_limiter",
                            api_key_auth.SlidingWindowRateLimiter(2, 60))
        db.execute.return_value = _result(first=None)
        plain, _, _ = generate_api_key()

        codes = [(await client.get("/whoami", headers={"X-API-Key": plain})).status_code
                 for _ in range(3)]

        assert codes == [401, 401, 429]
        assert db.execute.await_count == 2
