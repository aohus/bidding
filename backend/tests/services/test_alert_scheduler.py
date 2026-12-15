"""알림 백그라운드 잡 스케줄러 (개찰결과 수집 등) — DB/외부 호출은 mock."""
from contextlib import asynccontextmanager
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import alert_scheduler as mod
from app.services.alert_scheduler import AlertScheduler

pytestmark = pytest.mark.asyncio

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=mod.KST)


@pytest.fixture
def session_factory():
    sessions = []

    @asynccontextmanager
    async def _factory():
        session = MagicMock(name=f"session{len(sessions)}")
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        sessions.append(session)
        yield session

    with patch.object(mod, "AsyncSessionLocal", _factory):
        yield sessions


@pytest.fixture
def scheduler():
    s = AlertScheduler()
    s.FETCH_PAUSE_SECONDS = 0
    return s


class TestCollectOpeningResults:
    async def test_fetches_each_target_in_own_session(self, scheduler, session_factory):
        targets = [("A", "000"), ("B", "001")]
        with patch.object(mod, "list_pending_result_targets", AsyncMock(return_value=targets)) as lst, \
             patch.object(mod, "get_or_fetch_opening_results", AsyncMock(return_value=[])) as fetch:
            count = await scheduler.collect_opening_results(now=NOW)

        assert count == 2
        kwargs = lst.await_args.kwargs
        assert kwargs["now_str"] == "202612151200"
        assert kwargs["oldest_str"] == "202612010000"  # 14일 전 00:00
        assert kwargs["limit"] == scheduler.MAX_RESULT_FETCHES_PER_RUN
        assert [c.args[1:3] for c in fetch.await_args_list] == targets
        # 대상 조회 세션 1 + 대상별 세션 2
        assert len(session_factory) == 3

    async def test_one_failure_does_not_stop_others(self, scheduler, session_factory):
        targets = [("A", "000"), ("B", "000")]
        fetch = AsyncMock(side_effect=[RuntimeError("boom"), []])
        with patch.object(mod, "list_pending_result_targets", AsyncMock(return_value=targets)), \
             patch.object(mod, "get_or_fetch_opening_results", fetch):
            count = await scheduler.collect_opening_results(now=NOW)

        assert count == 1
        assert fetch.await_count == 2


class TestRunCycle:
    async def test_runs_enabled_jobs_and_isolates_failures(self, scheduler):
        calls = []

        async def bad():
            calls.append("bad")
            raise RuntimeError("x")

        async def good():
            calls.append("good")

        with patch.object(scheduler, "enabled_jobs", return_value=[("bad", bad), ("good", good)]):
            await scheduler.run_cycle()

        assert calls == ["bad", "good"]

    async def test_concurrent_cycle_is_skipped(self, scheduler):
        await scheduler._lock.acquire()
        job = AsyncMock()
        try:
            with patch.object(scheduler, "enabled_jobs", return_value=[("job", job)]):
                await scheduler.run_cycle()
        finally:
            scheduler._lock.release()
        job.assert_not_awaited()

    def test_collector_job_follows_setting(self, scheduler):
        with patch.object(mod.settings, "ENABLE_OPENING_RESULT_COLLECTOR", False):
            assert "opening_results" not in dict(scheduler.enabled_jobs())
        with patch.object(mod.settings, "ENABLE_OPENING_RESULT_COLLECTOR", True):
            assert "opening_results" in dict(scheduler.enabled_jobs())


class TestMatchNewBids:
    async def test_matches_each_search_in_own_session_and_commits(self, scheduler, session_factory):
        searches = [MagicMock(search_id="s1"), MagicMock(search_id="s2")]
        match = AsyncMock(side_effect=[3, RuntimeError("bad search")])
        with patch.object(mod, "list_alert_enabled_searches", AsyncMock(return_value=searches)), \
             patch.object(mod, "match_search", match):
            total = await scheduler.match_new_bids(now=NOW)

        assert total == 3
        assert match.await_count == 2
        first_session = session_factory[1]
        first_session.commit.assert_awaited()
        failed_session = session_factory[2]
        failed_session.rollback.assert_awaited()

    def test_matcher_job_follows_setting(self, scheduler):
        with patch.object(mod.settings, "ENABLE_ALERT_MATCHER", False):
            assert "new_bid_matches" not in dict(scheduler.enabled_jobs())
        with patch.object(mod.settings, "ENABLE_ALERT_MATCHER", True):
            assert "new_bid_matches" in dict(scheduler.enabled_jobs())


class TestScanNoticeDocs:
    async def test_dedupes_targets_across_searches_and_saves_each(self, scheduler, session_factory):
        n1 = MagicMock(bid_ntce_no="N1", bid_ntce_ord="000")
        n2 = MagicMock(bid_ntce_no="N2", bid_ntce_ord="000")
        searches = [MagicMock(search_id="s1"), MagicMock(search_id="s2")]
        targets = AsyncMock(side_effect=[[n1, n2], [n2]])
        result = MagicMock(status="ok")
        scan = AsyncMock(return_value=result)
        save = AsyncMock()
        with patch.object(mod, "list_alert_enabled_searches", AsyncMock(return_value=searches)), \
             patch.object(mod, "list_doc_scan_targets", targets), \
             patch.object(mod, "scan_notice_document", scan), \
             patch.object(mod, "save_scan_result", save):
            count = await scheduler.scan_notice_docs(now=NOW)

        assert count == 2
        assert [c.args[1].bid_ntce_no for c in scan.await_args_list] == ["N1", "N2"]
        assert [c.args[1:] for c in save.await_args_list] == [("N1", "000", result), ("N2", "000", result)]

    async def test_respects_per_run_limit(self, scheduler, session_factory):
        scheduler.MAX_DOC_SCANS_PER_RUN = 1
        notices = [MagicMock(bid_ntce_no=f"N{i}", bid_ntce_ord="000") for i in range(3)]
        with patch.object(mod, "list_alert_enabled_searches", AsyncMock(return_value=[MagicMock()])), \
             patch.object(mod, "list_doc_scan_targets", AsyncMock(return_value=notices)), \
             patch.object(mod, "scan_notice_document", AsyncMock(return_value=MagicMock())) as scan, \
             patch.object(mod, "save_scan_result", AsyncMock()):
            assert await scheduler.scan_notice_docs(now=NOW) == 1
        assert scan.await_count == 1

    def test_job_order_scans_before_matching(self, scheduler):
        with patch.multiple(mod.settings, ENABLE_OPENING_RESULT_COLLECTOR=True,
                            ENABLE_BID_DOC_SCAN=True, ENABLE_ALERT_MATCHER=True):
            names = [name for name, _ in scheduler.enabled_jobs()]
        assert names == ["opening_results", "notice_docs", "new_bid_matches"]
