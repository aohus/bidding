"""마감 임박(D-1 / D-day) 알림 조회 — 실제 PostgreSQL."""
import pytest

from app.models.user import UserBookmark
from app.services.alert_service import list_deadline_alerts

pytestmark = pytest.mark.asyncio

TODAY = "20261215"
NOW = "202612150800"


async def _bookmark(db, user, notice, status="interested", ord_=None):
    bm = UserBookmark(
        user_id=user.user_id,
        bid_notice_no=notice.bid_ntce_no,
        bid_notice_ord=ord_ if ord_ is not None else notice.bid_ntce_ord,
        bid_notice_name=notice.data["bidNtceNm"],
        status=status,
    )
    db.add(bm)
    await db.flush()
    return bm


async def test_returns_d_day_and_d_minus_1_for_unfinished_bookmarks(db, make_user, make_notice):
    user = await make_user()
    today = await make_notice("D0", bid_close_dt="202612151000")
    tomorrow = await make_notice("D1", bid_close_dt="202612161800")
    await _bookmark(db, user, today)
    await _bookmark(db, user, tomorrow)

    items = await list_deadline_alerts(db, user.user_id, TODAY, NOW)

    assert [(i.bid.bid_ntce_no, i.d_day) for i in items] == [("D0", 0), ("D1", 1)]
    assert items[0].bid.bid_close_dt == "202612151000"
    assert items[0].bid.ntce_instt_nm == "테스트기관"


async def test_excludes_completed_closed_other_days_and_other_users(db, make_user, make_notice):
    user = await make_user()
    other = await make_user()
    done = await make_notice("DONE", bid_close_dt="202612151000")
    closed = await make_notice("CLOSED", bid_close_dt="202612150700")  # NOW 이전 마감
    later = await make_notice("LATER", bid_close_dt="202612171000")  # D-2
    no_dt = await make_notice("NODT", bid_close_dt=None)
    foreign = await make_notice("FOREIGN", bid_close_dt="202612151000")
    await _bookmark(db, user, done, status="bid_completed")
    await _bookmark(db, user, closed)
    await _bookmark(db, user, later)
    await _bookmark(db, user, no_dt)
    await _bookmark(db, other, foreign)

    items = await list_deadline_alerts(db, user.user_id, TODAY, NOW)

    assert items == []


async def test_matches_bookmark_with_empty_ord_to_000(db, make_user, make_notice):
    user = await make_user()
    notice = await make_notice("EMPTYORD", bid_close_dt="202612151000")
    await _bookmark(db, user, notice, ord_="")

    items = await list_deadline_alerts(db, user.user_id, TODAY, NOW)

    assert [i.bid.bid_ntce_no for i in items] == ["EMPTYORD"]
