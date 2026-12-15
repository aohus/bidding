"""개찰결과 알림 조회 + 수집 대상 선정 — 실제 PostgreSQL."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import update

from app.models.bid import BidOpeningResult
from app.models.user import UserBookmark
from app.services.alert_service import (
    list_opening_result_alerts,
    list_pending_result_targets,
)
from app.services.bookmark_service import refresh_dashboard_for_user

pytestmark = pytest.mark.asyncio

BIZ = "123-45-67890"
NOW = datetime.now(timezone.utc)
LONG_AGO = NOW - timedelta(days=1)


async def _bookmark(db, user, no, status="bid_completed", ord_="000"):
    bm = UserBookmark(
        user_id=user.user_id, bid_notice_no=no, bid_notice_ord=ord_,
        bid_notice_name=f"북마크 {no}", status=status, bid_price=95_000_000,
    )
    db.add(bm)
    await db.flush()
    return bm


async def _result(db, no, data, fetched_at=LONG_AGO):
    db.add(BidOpeningResult(bid_ntce_no=no, bid_ntce_ord="000", data=data))
    await db.flush()
    await db.execute(
        update(BidOpeningResult)
        .where(BidOpeningResult.bid_ntce_no == no)
        .values(fetched_at=fetched_at)
    )


def _rows(mine_rank="2"):
    return [
        {"opengRank": "1", "prcbdrBizno": "999", "bidprcAmt": "90000000", "bidprcrt": "87.1"},
        {"opengRank": mine_rank, "prcbdrBizno": BIZ.replace("-", ""), "bidprcAmt": "95000000",
         "bidprcrt": "88.2"},
    ]


class TestOpeningResultAlerts:
    async def test_returns_completed_bookmarks_with_my_rank(self, db, make_user, make_notice):
        user = await make_user(business_number=BIZ)
        await make_notice("OR1", openg_dt="202612141000")
        bm = await _bookmark(db, user, "OR1")
        await _result(db, "OR1", _rows())
        await refresh_dashboard_for_user(db, user.user_id)

        items, next_cursor, has_more = await list_opening_result_alerts(
            db, user.user_id, since=NOW - timedelta(days=2), after=None, limit=10, now=NOW,
        )

        assert has_more is False and next_cursor
        [item] = items
        assert item.bookmark_id == bm.bookmark_id
        assert item.my_rank == 2 and item.is_winner is False
        assert item.total_bidders == 2
        assert item.winning_bid_price == "90000000"
        assert item.my_bid_rate == "88.2"
        assert item.bid.bid_ntce_no == "OR1"

    async def test_excludes_interested_empty_unsettled_and_old(self, db, make_user, make_notice):
        user = await make_user(business_number=BIZ)
        for no in ("INT", "EMPTY", "ERR", "FRESH", "OLD"):
            await make_notice(no, openg_dt="202612141000")
        await _bookmark(db, user, "INT", status="interested")
        await _result(db, "INT", _rows())
        await _bookmark(db, user, "EMPTY")
        await _result(db, "EMPTY", [])
        await _bookmark(db, user, "ERR")
        await _result(db, "ERR", None)
        await _bookmark(db, user, "FRESH")
        await _result(db, "FRESH", _rows(), fetched_at=NOW)  # 안정화 지연 이전
        await _bookmark(db, user, "OLD")
        await _result(db, "OLD", _rows(), fetched_at=NOW - timedelta(days=5))

        items, _, _ = await list_opening_result_alerts(
            db, user.user_id, since=NOW - timedelta(days=2), after=None, limit=10, now=NOW,
        )

        assert items == []

    async def test_cursor_pages_without_gaps(self, db, make_user, make_notice):
        user = await make_user()
        for no in ("P1", "P2", "P3"):
            await make_notice(no, openg_dt="202612141000")
            await _bookmark(db, user, no)
            await _result(db, no, _rows(), fetched_at=LONG_AGO)  # 같은 시각 → id 로 구분

        since = NOW - timedelta(days=2)
        page1, cur1, more1 = await list_opening_result_alerts(
            db, user.user_id, since=since, after=None, limit=2, now=NOW)
        page2, cur2, more2 = await list_opening_result_alerts(
            db, user.user_id, since=since, after=cur1, limit=2, now=NOW)
        page3, _, more3 = await list_opening_result_alerts(
            db, user.user_id, since=since, after=cur2, limit=2, now=NOW)

        seen = [i.bid.bid_ntce_no for i in page1 + page2]
        assert (len(page1), more1, len(page2), more2) == (2, True, 1, False)
        assert sorted(seen) == ["P1", "P2", "P3"]
        assert page3 == [] and more3 is False

    async def test_my_rank_none_without_business_number(self, db, make_user, make_notice):
        user = await make_user(business_number=None)
        await make_notice("NB", openg_dt="202612141000")
        await _bookmark(db, user, "NB")
        await _result(db, "NB", _rows())
        await refresh_dashboard_for_user(db, user.user_id)

        [item], _, _ = await list_opening_result_alerts(
            db, user.user_id, since=NOW - timedelta(days=2), after=None, limit=10, now=NOW)

        assert item.my_rank is None and item.is_winner is False
        assert item.total_bidders == 2


class TestPendingResultTargets:
    async def test_selects_completed_bookmarks_after_opening_without_result(
        self, db, make_user, make_notice
    ):
        u1, u2 = await make_user(), await make_user()
        await make_notice("T_OPENED", openg_dt="202612150900")
        await make_notice("T_EMPTY", openg_dt="202612150800")
        await make_notice("T_DONE", openg_dt="202612150900")
        await make_notice("T_FUTURE", openg_dt="202612151600")
        await make_notice("T_TOO_OLD", openg_dt="202611010900")
        await make_notice("T_INTERESTED", openg_dt="202612150900")
        for user in (u1, u2):  # 같은 공고를 두 사용자가 북마크 → 1번만
            await _bookmark(db, user, "T_OPENED")
        await _bookmark(db, u1, "T_EMPTY")
        await _result(db, "T_EMPTY", [])
        await _bookmark(db, u1, "T_DONE")
        await _result(db, "T_DONE", _rows())
        await _bookmark(db, u1, "T_FUTURE")
        await _bookmark(db, u1, "T_TOO_OLD")
        await _bookmark(db, u1, "T_INTERESTED", status="interested")

        targets = await list_pending_result_targets(
            db, now_str="202612151200", oldest_str="202612010000", limit=10,
        )

        assert targets == [("T_OPENED", "000"), ("T_EMPTY", "000")]


class TestCompletedAfterResult:
    async def test_bookmark_completed_after_result_is_alerted_at_completion(self, db, make_user, make_notice):
        """결과가 먼저 확보되고 나중에 투찰완료로 바꾼 북마크도 누락되지 않는다."""
        user = await make_user()
        await make_notice("LATE", openg_dt="202612141000")
        bm = await _bookmark(db, user, "LATE")
        await _result(db, "LATE", _rows(), fetched_at=NOW - timedelta(days=3))
        bm.bid_completed_at = NOW - timedelta(minutes=10)
        await db.flush()

        items, _, _ = await list_opening_result_alerts(
            db, user.user_id, since=NOW - timedelta(hours=1), after=None, limit=10, now=NOW)

        assert [i.bid.bid_ntce_no for i in items] == ["LATE"]

    async def test_cursor_uses_alert_time(self, db, make_user, make_notice):
        user = await make_user()
        for no, completed in (("EARLY", None), ("LATE", NOW - timedelta(minutes=5))):
            await make_notice(no, openg_dt="202612141000")
            bm = await _bookmark(db, user, no)
            await _result(db, no, _rows(), fetched_at=NOW - timedelta(hours=2))
            bm.bid_completed_at = completed
        await db.flush()

        page1, cur, _ = await list_opening_result_alerts(
            db, user.user_id, since=NOW - timedelta(days=1), after=None, limit=1, now=NOW)
        page2, _, more = await list_opening_result_alerts(
            db, user.user_id, since=NOW - timedelta(days=1), after=cur, limit=1, now=NOW)

        assert [i.bid.bid_ntce_no for i in page1 + page2] == ["EARLY", "LATE"]
        assert more is False
