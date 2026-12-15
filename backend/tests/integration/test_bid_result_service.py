"""개찰결과 캐시 → API 폴백 (bids.get_bid_results 에서 분리한 로직) — 실제 PostgreSQL.

분리 전 동작을 그대로 고정한다:
  data=[...] → 캐시 반환 (API 호출 없음)
  data=NULL  → 3분 에러 쿨다운
  data=[]    → 10분 빈 결과 쿨다운
  개찰 30분 전까지는 API 호출 안 함
  API 성공 → 저장 / API 실패 → data=NULL 저장
"""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select, update

from app.models.bid import BidOpeningResult
from app.schemas.bid import BidResultItem
from app.services import bid_result_service
from app.services.bid_result_service import KST, get_or_fetch_opening_results

pytestmark = pytest.mark.asyncio

NOW = datetime(2026, 12, 15, 15, 0, tzinfo=KST)


def _item(rank="1", biz="1234567890"):
    return BidResultItem(bidNtceNo="R1", opengRank=rank, prcbdrBizno=biz, bidprcAmt="1000")


async def _seed_cache(db, data, age: timedelta):
    db.add(BidOpeningResult(bid_ntce_no="R1", bid_ntce_ord="000", data=data))
    await db.flush()
    await db.execute(
        update(BidOpeningResult)
        .where(BidOpeningResult.bid_ntce_no == "R1")
        .values(fetched_at=datetime.now(timezone.utc) - age)
    )


async def _cached(db):
    return (
        await db.execute(select(BidOpeningResult).where(BidOpeningResult.bid_ntce_no == "R1"))
    ).scalar_one_or_none()


@pytest.fixture
def api():
    with patch.object(
        bid_result_service.narajangter_service, "get_bid_opening_results", AsyncMock()
    ) as mock:
        yield mock


async def test_non_empty_cache_is_returned_without_api(db, make_notice, api):
    await make_notice("R1", openg_dt="202612151400")
    await _seed_cache(db, [_item().model_dump()], age=timedelta(days=1))

    items = await get_or_fetch_opening_results(db, "R1", "000", now=NOW)

    assert [i["opengRank"] for i in items] == ["1"]
    api.assert_not_awaited()


@pytest.mark.parametrize(
    "data,age,should_call",
    [
        (None, timedelta(minutes=1), False),  # 에러 쿨다운 중
        (None, timedelta(minutes=4), True),  # 에러 쿨다운 경과
        ([], timedelta(minutes=5), False),  # 빈 결과 쿨다운 중
        ([], timedelta(minutes=11), True),  # 빈 결과 쿨다운 경과
    ],
)
async def test_cooldowns(db, make_notice, api, data, age, should_call):
    await make_notice("R1", openg_dt="202612151400")
    await _seed_cache(db, data, age=age)
    api.return_value = []

    items = await get_or_fetch_opening_results(db, "R1", "000", now=NOW)

    assert items == []
    assert api.await_count == (1 if should_call else 0)


async def test_does_not_call_api_before_preopen_window(db, make_notice, api):
    await make_notice("R1", openg_dt="202612151600")  # NOW + 60분

    items = await get_or_fetch_opening_results(db, "R1", "000", now=NOW)

    assert items == []
    api.assert_not_awaited()
    assert await _cached(db) is None


async def test_api_success_is_cached(db, make_notice, api):
    await make_notice("R1", openg_dt="202612151400")
    api.return_value = [_item("1"), _item("2", biz="999")]

    items = await get_or_fetch_opening_results(db, "R1", "000", now=NOW)

    assert [i["opengRank"] for i in items] == ["1", "2"]
    cached = await _cached(db)
    assert [d["opengRank"] for d in cached.data] == ["1", "2"]


async def test_api_failure_stores_null_for_error_cooldown(db, make_notice, api):
    await make_notice("R1", openg_dt="202612151400")
    api.side_effect = RuntimeError("upstream down")

    items = await get_or_fetch_opening_results(db, "R1", "000", now=NOW)

    assert items == []
    cached = await _cached(db)
    assert cached is not None and cached.data is None


async def test_paginates_until_short_page(db, make_notice, api):
    await make_notice("R1", openg_dt="202612151400")
    full = [_item(str(i)) for i in range(bid_result_service.RESULT_API_PAGE_SIZE)]
    api.side_effect = [full, [_item("x")]]

    items = await get_or_fetch_opening_results(db, "R1", "000", now=NOW)

    assert len(items) == bid_result_service.RESULT_API_PAGE_SIZE + 1
    assert api.await_count == 2
