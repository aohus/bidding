"""회귀: 개찰결과 에러 캐시(data=JSON null) 가 대시보드 갱신을 깨뜨리지 않아야 한다.

pg_insert(...).values(data=None) 은 JSONB 에 SQL NULL 이 아니라 JSON 'null' 을
저장한다. jsonb_array_length / jsonb_array_elements 는 스칼라에 대해 에러를 낸다.
"""
import pytest
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models.bid import BidOpeningResult
from app.models.user import BookmarkDashboardItem, UserBookmark
from app.services.bookmark_service import refresh_dashboard_for_user

pytestmark = pytest.mark.asyncio


async def test_refresh_survives_json_null_error_cache(db, make_user, make_notice):
    user = await make_user(business_number="1234567890")
    await make_notice("JNULL", openg_dt="202612141000")
    bm = UserBookmark(
        user_id=user.user_id, bid_notice_no="JNULL", bid_notice_ord="000",
        bid_notice_name="x", status="bid_completed",
    )
    db.add(bm)
    await db.flush()
    await db.execute(
        pg_insert(BidOpeningResult).values(bid_ntce_no="JNULL", bid_ntce_ord="000", data=None)
    )

    await refresh_dashboard_for_user(db, user.user_id)

    row = (
        await db.execute(
            select(BookmarkDashboardItem).where(BookmarkDashboardItem.bookmark_id == bm.bookmark_id)
        )
    ).scalar_one()
    assert row.openg_completed is False
    assert row.total_bidders is None
    assert row.rank_value is None
