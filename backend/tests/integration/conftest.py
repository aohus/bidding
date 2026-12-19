"""실제 PostgreSQL 에 붙는 통합 테스트.

TEST_DATABASE_URL (alembic upgrade head 가 적용된 DB) 이 없으면 전부 skip 된다.
각 테스트는 바깥 트랜잭션 안에서 돌고 끝나면 롤백되므로 데이터가 남지 않는다.
전용 빈 DB 를 쓸 것 — 커밋된 공고/동기화 로그가 있으면 matcher 테스트가 오염된다.

    export PGPASS=<임의의 로컬 비밀번호>
    docker run -d --name bidalerts-pg -e POSTGRES_PASSWORD="$PGPASS" \\
        -e POSTGRES_DB=bidding_db -p 55432:5432 postgres:14.15-alpine
    export TEST_DATABASE_URL="postgresql+asyncpg://postgres:$PGPASS@localhost:55432/bidding_db"
    DATABASE_URL="$TEST_DATABASE_URL" alembic upgrade head
    pytest tests/integration
"""
import os
import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.models.bid import BidNotice
from app.models.user import User

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL not set")


def pytest_collection_modifyitems(config, items):
    if TEST_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL not set")
    for item in items:
        if "tests/integration" in str(item.fspath):
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def _fresh_license_catalog():
    """업종 목록 캐시는 프로세스 전역 — 테스트마다 비워 각 트랜잭션의 데이터로 다시 읽게 한다."""
    from app.services import license_catalog

    license_catalog.clear_catalog()
    yield
    license_catalog.clear_catalog()


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(
            bind=conn,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()
    await engine.dispose()


@pytest_asyncio.fixture
async def make_user(db):
    async def _make(business_number=None) -> User:
        suffix = uuid.uuid4().hex[:8]
        user = User(
            username=f"u{suffix}",
            email=f"{suffix}@example.com",
            password_hash="x",
            business_number=business_number,
        )
        db.add(user)
        await db.flush()
        return user

    return _make


@pytest_asyncio.fixture
async def make_notice(db):
    async def _make(no: str, ord_: str = "000", created_at=None, **kw) -> BidNotice:
        data = {
            "bidNtceNo": no,
            "bidNtceOrd": ord_,
            "bidNtceNm": kw.pop("name", f"공고 {no}"),
            "ntceInsttNm": "테스트기관",
            "dminsttNm": "수요기관",
            "bidNtceDtlUrl": f"https://www.g2b.go.kr/{no}",
        }
        data.update(kw.pop("data", {}))
        notice = BidNotice(
            bid_ntce_no=no,
            bid_ntce_ord=ord_,
            rgst_dt=kw.pop("rgst_dt", "202612150900"),
            bid_close_dt=kw.pop("bid_close_dt", None),
            openg_dt=kw.pop("openg_dt", None),
            presmpt_prce=kw.pop("presmpt_prce", 100_000_000),
            main_cnsty_nm=kw.pop("main_cnsty_nm", None),
            data=data,
            created_at=created_at or datetime(2026, 12, 15, tzinfo=timezone.utc),
        )
        db.add(notice)
        await db.flush()
        return notice

    return _make
