"""신규공고 matcher + /alerts/new-bids 조회 — 실제 PostgreSQL.

matcher 는 알림 켜진 저장검색마다 '준비 완료' 공고를 평가해 alert_matches 에
한 번만 기록한다. 조회는 match_id 커서로 페이징한다.
"""
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models.alert import AlertMatch
from app.models.bid import BidJntcontrctDutyRgn, BidLicenseLimit, DataSyncLog
from app.models.user import SavedSearch
from app.services.alert_matcher import list_new_bid_alerts, match_search

pytestmark = pytest.mark.asyncio

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone(timedelta(hours=9)))
CREATED = NOW - timedelta(hours=1)  # 공고 삽입 시각
ENABLED_AT = NOW - timedelta(days=1)  # 알림 켠 시각
RGST = "202612151000"


async def _search(db, user, filters=None, rules=None, enabled=True, enabled_at=ENABLED_AT):
    search = SavedSearch(
        user_id=user.user_id, search_name="조경", filters=filters or {},
        alert_enabled=enabled, alert_enabled_at=enabled_at, alert_rules=rules or {},
    )
    db.add(search)
    await db.flush()
    return search


async def _mark_window(db, rgst=RGST, sub=True, daily=False):
    if daily:
        start, end = rgst[:8] + "0000", rgst[:8] + "2359"
    else:
        start, end = rgst[:10] + "00", rgst[:10] + "59"
    db.add(DataSyncLog(sync_timestamp=start, window_end=end, sub_datasets_synced=sub))
    await db.flush()


async def _license(db, no, name="조경식재공사업", ord_="000"):
    db.add(BidLicenseLimit(bid_ntce_no=no, bid_ntce_ord=ord_, lmt_grp_no="1", lmt_sno="1",
                           lcns_lmt_nm=name, permsn_indstryty_list=name))
    await db.flush()


async def _duty_rgn(db, no, name, sno=1):
    db.add(BidJntcontrctDutyRgn(bid_ntce_no=no, bid_ntce_ord="000", sno=sno,
                                jntcontrct_duty_rgn_nm=name))
    await db.flush()


async def _matched(db, search):
    rows = await db.execute(
        select(AlertMatch.bid_ntce_no).where(AlertMatch.search_id == search.search_id)
        .order_by(AlertMatch.bid_ntce_no)
    )
    return [r for (r,) in rows.all()]


@pytest_asyncio.fixture
async def ready_notice(db, make_notice):
    async def _make(no, **kw):
        notice = await make_notice(no, created_at=kw.pop("created_at", CREATED),
                                   rgst_dt=kw.pop("rgst_dt", RGST), **kw)
        return notice
    await _mark_window(db)
    return _make


class TestReadiness:
    async def test_matches_when_window_marked(self, db, make_user, ready_notice):
        user = await make_user()
        search = await _search(db, user)
        await ready_notice("N1")

        assert await match_search(db, search, now=NOW) == 1
        assert await _matched(db, search) == ["N1"]

    async def test_waits_for_window_mark_then_times_out(self, db, make_user, make_notice):
        user = await make_user()
        search = await _search(db, user)
        await make_notice("NOMARK", created_at=CREATED, rgst_dt=RGST)

        assert await match_search(db, search, now=NOW) == 0
        # 6시간이 지나면 마킹 없이도 평가한다 (실패 윈도우가 영구 보류되지 않게)
        assert await match_search(db, search, now=CREATED + timedelta(hours=7)) == 1

    async def test_daily_window_mark_also_counts(self, db, make_user, make_notice):
        user = await make_user()
        search = await _search(db, user)
        await make_notice("DAILY", created_at=CREATED, rgst_dt="202612140930")
        await _mark_window(db, rgst="202612140930", daily=True)

        assert await match_search(db, search, now=NOW) == 1


class TestScope:
    async def test_only_notices_created_after_enabling(self, db, make_user, ready_notice):
        user = await make_user()
        search = await _search(db, user, enabled_at=CREATED + timedelta(minutes=1))
        await ready_notice("BEFORE")

        assert await match_search(db, search, now=NOW) == 0

    async def test_is_idempotent(self, db, make_user, ready_notice):
        user = await make_user()
        search = await _search(db, user)
        await ready_notice("N1")

        assert await match_search(db, search, now=NOW) == 1
        assert await match_search(db, search, now=NOW) == 0
        assert await _matched(db, search) == ["N1"]

    async def test_applies_saved_search_filters(self, db, make_user, ready_notice):
        user = await make_user()
        search = await _search(db, user, filters={"priceEnd": "50000000"})
        await ready_notice("CHEAP", presmpt_prce=30_000_000)
        await ready_notice("PRICEY", presmpt_prce=900_000_000)

        await match_search(db, search, now=NOW)

        assert await _matched(db, search) == ["CHEAP"]


class TestPersonalRules:
    async def test_main_cnsty_exclude_wins_over_industry_include(self, db, make_user, ready_notice):
        user = await make_user()
        search = await _search(db, user, rules={
            "mainCnstyInclude": ["조경식재공사", "나무병원"],
            "mainCnstyExclude": ["조경시설물"],
            "industryInclude": ["조경"],
        })
        await ready_notice("PLANT", main_cnsty_nm="조경식재공사")
        await ready_notice("TREE", main_cnsty_nm="나무병원")
        await ready_notice("FACILITY", main_cnsty_nm="조경시설물설치공사")
        await _license(db, "FACILITY")  # 업종은 조경이지만 주공종 제외가 우선
        await ready_notice("LIC_ONLY", main_cnsty_nm=None)
        await _license(db, "LIC_ONLY", name="조경공사업")  # 주공종 정보 없어도 업종 조경 → 통과
        await ready_notice("ROAD", main_cnsty_nm="도로포장공사")
        await _license(db, "ROAD", name="토목공사업")

        await match_search(db, search, now=NOW)

        assert await _matched(db, search) == ["LIC_ONLY", "PLANT", "TREE"]

    async def test_jntcontrct_allowed_regions(self, db, make_user, ready_notice):
        user = await make_user()
        search = await _search(db, user, rules={"jntcontrctAllowedRgns": ["경기"]})
        await ready_notice("NO_DUTY")
        await ready_notice("GG")
        await _duty_rgn(db, "GG", "경기도")
        await ready_notice("SEOUL")
        await _duty_rgn(db, "SEOUL", "서울특별시")
        await ready_notice("MIXED")
        await _duty_rgn(db, "MIXED", "서울특별시", sno=1)
        await _duty_rgn(db, "MIXED", "경기도 수원시", sno=2)

        await match_search(db, search, now=NOW)

        assert await _matched(db, search) == ["GG", "MIXED", "NO_DUTY"]

    async def test_jntcontrct_rule_waits_for_sub_datasets(self, db, make_user, make_notice):
        user = await make_user()
        search = await _search(db, user, rules={"jntcontrctAllowedRgns": ["경기"]})
        await make_notice("SUBPENDING", created_at=CREATED, rgst_dt=RGST)
        await _mark_window(db, sub=False)

        assert await match_search(db, search, now=NOW) == 0
        assert await match_search(db, search, now=CREATED + timedelta(hours=25)) == 1

    async def test_invalid_stored_rules_skip_search(self, db, make_user, ready_notice):
        user = await make_user()
        search = await _search(db, user, rules={"bogus": 1})
        await ready_notice("N1")

        assert await match_search(db, search, now=NOW) == 0


class TestListNewBidAlerts:
    async def test_pages_by_cursor_and_settles(self, db, make_user, ready_notice):
        user = await make_user()
        other = await make_user()
        search = await _search(db, user)
        other_search = await _search(db, other)
        for no in ("A1", "A2", "A3"):
            await ready_notice(no)
        await match_search(db, search, now=NOW)
        await match_search(db, other_search, now=NOW)
        real_now = datetime.now(timezone.utc)
        later = real_now + timedelta(minutes=5)
        since = real_now - timedelta(days=1)

        page1, cur1, more1 = await list_new_bid_alerts(
            db, user.user_id, after=None, since=since, limit=2, now=later)
        page2, cur2, more2 = await list_new_bid_alerts(
            db, user.user_id, after=cur1, since=since, limit=2, now=later)
        unsettled, _, _ = await list_new_bid_alerts(
            db, user.user_id, after=None, since=since, limit=10, now=real_now)

        assert (len(page1), more1, len(page2), more2) == (2, True, 1, False)
        assert sorted(i.bid.bid_ntce_no for i in page1 + page2) == ["A1", "A2", "A3"]
        assert page1[0].search_id == search.search_id
        assert page1[0].search_name == "조경"
        assert unsettled == []  # 방금 기록된 매칭은 안정화 지연 동안 숨김
