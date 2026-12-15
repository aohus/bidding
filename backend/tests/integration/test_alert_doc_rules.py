"""공고문 본문 규칙(excludeDocKeywords) + 스캔 대상/결과 저장 — 실제 PostgreSQL."""
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select, update

from app.models.alert import AlertMatch
from app.models.bid import BidNoticeDoc, DataSyncLog
from app.models.user import SavedSearch
from app.services.alert_matcher import list_doc_scan_targets, match_search
from app.services.bid_docs.scanner import DocScanResult
from app.services.bid_docs.store import MAX_SCAN_ATTEMPTS, save_scan_result

pytestmark = pytest.mark.asyncio

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone(timedelta(hours=9)))
CREATED = NOW - timedelta(hours=1)
RGST = "202612151000"
RULES = {"excludeDocKeywords": ["사전 조사", "실태조사"]}


@pytest_asyncio.fixture
async def search(db, make_user):
    user = await make_user()
    s = SavedSearch(user_id=user.user_id, search_name="본문규칙", filters={},
                    alert_enabled=True, alert_enabled_at=NOW - timedelta(days=1), alert_rules=RULES)
    db.add(s)
    db.add(DataSyncLog(sync_timestamp=RGST[:10] + "00", window_end=RGST[:10] + "59", sub_datasets_synced=True))
    await db.flush()
    return s


@pytest_asyncio.fixture
async def notice(db, make_notice):
    async def _make(no, created_at=CREATED):
        return await make_notice(no, created_at=created_at, rgst_dt=RGST)
    return _make


async def _doc(db, no, status, text=None, attempts=1, scanned_at=None):
    db.add(BidNoticeDoc(bid_ntce_no=no, bid_ntce_ord="000", status=status,
                        text_compact=text, attempts=attempts))
    await db.flush()
    if scanned_at:
        await db.execute(update(BidNoticeDoc).where(BidNoticeDoc.bid_ntce_no == no)
                         .values(scanned_at=scanned_at))


async def _matches(db, s):
    rows = await db.execute(
        select(AlertMatch.bid_ntce_no, AlertMatch.doc_check)
        .where(AlertMatch.search_id == s.search_id).order_by(AlertMatch.bid_ntce_no))
    return [tuple(r) for r in rows.all()]


class TestDocRule:
    async def test_keyword_in_document_excludes(self, db, search, notice):
        await notice("HIT")
        await _doc(db, "HIT", "ok", text="본공사는사전조사를실시한다")  # 규칙의 공백은 무시
        await notice("HIT2")
        await _doc(db, "HIT2", "ok", text="현장실태조사포함")
        await notice("CLEAN")
        await _doc(db, "CLEAN", "ok", text="일반공사입니다")

        await match_search(db, search, now=NOW)

        assert await _matches(db, search) == [("CLEAN", "passed")]

    async def test_waits_for_scan_then_unverified_after_timeout(self, db, search, notice):
        await notice("PENDING")
        await notice("RETRYING")
        await _doc(db, "RETRYING", "failed", attempts=1)

        assert await match_search(db, search, now=NOW) == 0
        assert await match_search(db, search, now=CREATED + timedelta(hours=7)) == 2
        assert await _matches(db, search) == [("PENDING", "unverified"), ("RETRYING", "unverified")]

    async def test_terminal_non_ok_statuses_are_unverified(self, db, search, notice):
        for no, status, attempts in (("NODOC", "no_doc", 1), ("UNSUP", "unsupported", 1),
                                     ("GAVEUP", "failed", MAX_SCAN_ATTEMPTS)):
            await notice(no)
            await _doc(db, no, status, attempts=attempts)

        await match_search(db, search, now=NOW)

        assert await _matches(db, search) == [
            ("GAVEUP", "unverified"), ("NODOC", "unverified"), ("UNSUP", "unverified")]


class TestScanTargets:
    async def test_lists_unscanned_and_retryable_candidates(self, db, search, notice):
        await notice("NEW")
        await notice("DONE")
        await _doc(db, "DONE", "ok", text="x")
        await notice("RECENT_FAIL")
        await _doc(db, "RECENT_FAIL", "failed", attempts=1, scanned_at=datetime.now(timezone.utc))
        await notice("OLD_FAIL")
        await _doc(db, "OLD_FAIL", "failed", attempts=1,
                   scanned_at=datetime.now(timezone.utc) - timedelta(hours=1))
        await notice("GAVEUP")
        await _doc(db, "GAVEUP", "failed", attempts=MAX_SCAN_ATTEMPTS,
                   scanned_at=datetime.now(timezone.utc) - timedelta(hours=1))

        targets = await list_doc_scan_targets(db, search, now=NOW, limit=10)

        assert sorted(t.bid_ntce_no for t in targets) == ["NEW", "OLD_FAIL"]

    async def test_no_targets_without_doc_rule(self, db, search, notice):
        search.alert_rules = {}
        await notice("NEW")
        assert await list_doc_scan_targets(db, search, now=NOW, limit=10) == []


class TestSaveScanResult:
    async def test_upsert_counts_attempts_and_replaces_result(self, db, make_notice):
        await make_notice("SAVE")
        await save_scan_result(db, "SAVE", "000", DocScanResult("failed", error="timeout"))
        await save_scan_result(db, "SAVE", "000", DocScanResult("ok", text_compact="본문", source_file_nm="공고문.hwpx"))

        doc = (await db.execute(select(BidNoticeDoc).where(BidNoticeDoc.bid_ntce_no == "SAVE"))).scalar_one()
        await db.refresh(doc)
        assert (doc.status, doc.attempts, doc.text_compact, doc.error) == ("ok", 2, "본문", None)
