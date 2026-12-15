"""알림 백그라운드 잡 — 알림 pull API 가 읽을 데이터를 미리 준비한다.

잡 (각각 설정으로 on/off, 실패는 서로 격리):
  - opening_results: 투찰완료 북마크의 개찰결과 수집 (외부 API 호출)
  - notice_docs: 본문 규칙이 있는 저장검색 후보의 입찰공고문 스캔 (외부 다운로드)
  - new_bid_matches: 알림 켜진 저장검색의 신규공고 매칭 (DB 만 사용)

발송은 하지 않는다. 사용자 개인 서버가 /alerts/* 를 polling 한다.
"""
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional

from app.core.config import settings
from app.db.database import AsyncSessionLocal
from app.services.alert_matcher import (
    list_alert_enabled_searches,
    list_doc_scan_targets,
    match_search,
)
from app.services.alert_service import KST, list_pending_result_targets
from app.services.bid_docs.downloader import new_download_client
from app.services.bid_docs.scanner import scan_notice_document
from app.services.bid_docs.store import save_scan_result
from app.services.bid_result_service import get_or_fetch_opening_results

logger = logging.getLogger(__name__)

Job = tuple[str, Callable[[], Awaitable[object]]]


class AlertScheduler:
    INTERVAL_SECONDS = 600
    RESULT_LOOKBACK_DAYS = 14
    MAX_RESULT_FETCHES_PER_RUN = 30
    FETCH_PAUSE_SECONDS = 0.5
    MAX_DOC_SCANS_PER_RUN = 20

    def __init__(self) -> None:
        self.is_running = False
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        if self.is_running:
            return
        self.is_running = True
        logger.info("Alert scheduler started")
        while self.is_running:
            await self.run_cycle()
            await asyncio.sleep(self.INTERVAL_SECONDS)

    async def stop(self) -> None:
        self.is_running = False
        logger.info("Alert scheduler stopped")

    def enabled_jobs(self) -> list[Job]:
        jobs: list[Job] = []
        if settings.ENABLE_OPENING_RESULT_COLLECTOR:
            jobs.append(("opening_results", self.collect_opening_results))
        if settings.ENABLE_BID_DOC_SCAN:
            jobs.append(("notice_docs", self.scan_notice_docs))
        if settings.ENABLE_ALERT_MATCHER:
            jobs.append(("new_bid_matches", self.match_new_bids))
        return jobs

    async def run_cycle(self) -> None:
        if self._lock.locked():
            logger.info("Alert cycle already running, skipped")
            return
        async with self._lock:
            for name, job in self.enabled_jobs():
                try:
                    await job()
                except Exception:
                    logger.exception("Alert job failed: %s", name)

    async def collect_opening_results(self, now: Optional[datetime] = None) -> int:
        """개찰 시각이 지난 투찰완료 북마크의 결과를 확보한다. 처리한 대상 수를 반환.

        쿨다운/개찰 전 차단은 get_or_fetch_opening_results 가 그대로 적용한다.
        """
        now = now or datetime.now(KST)
        oldest = (now - timedelta(days=self.RESULT_LOOKBACK_DAYS)).strftime("%Y%m%d0000")
        async with AsyncSessionLocal() as db:
            targets = await list_pending_result_targets(
                db,
                now_str=now.strftime("%Y%m%d%H%M"),
                oldest_str=oldest,
                limit=self.MAX_RESULT_FETCHES_PER_RUN,
            )

        done = 0
        for bid_ntce_no, bid_ntce_ord in targets:
            try:
                async with AsyncSessionLocal() as db:
                    await get_or_fetch_opening_results(db, bid_ntce_no, bid_ntce_ord)
                done += 1
            except Exception:
                logger.exception("Opening result collect failed: %s-%s", bid_ntce_no, bid_ntce_ord)
            await asyncio.sleep(self.FETCH_PAUSE_SECONDS)
        if targets:
            logger.info("Opening results collected: %d/%d", done, len(targets))
        return done


    async def match_new_bids(self, now: Optional[datetime] = None) -> int:
        """알림 켜진 저장검색마다 신규 매칭을 기록한다. 검색별 세션·커밋으로 실패를 격리."""
        now = now or datetime.now(KST)
        async with AsyncSessionLocal() as db:
            searches = await list_alert_enabled_searches(db)

        total = 0
        for search in searches:
            async with AsyncSessionLocal() as db:
                try:
                    total += await match_search(db, search, now)
                    await db.commit()
                except Exception:
                    await db.rollback()
                    logger.exception("Alert matching failed for search %s", search.search_id)
        if total:
            logger.info("New bid alert matches recorded: %d", total)
        return total


    async def scan_notice_docs(self, now: Optional[datetime] = None) -> int:
        """본문 규칙이 있는 저장검색 후보의 입찰공고문을 스캔·저장한다. 스캔 건수 반환."""
        now = now or datetime.now(KST)
        targets: dict[tuple[str, str], object] = {}
        async with AsyncSessionLocal() as db:
            for search in await list_alert_enabled_searches(db):
                remaining = self.MAX_DOC_SCANS_PER_RUN - len(targets)
                if remaining <= 0:
                    break
                for notice in await list_doc_scan_targets(db, search, now, remaining):
                    targets.setdefault((notice.bid_ntce_no, notice.bid_ntce_ord), notice)

        scanned = 0
        async with new_download_client() as client:
            for (bid_ntce_no, bid_ntce_ord), notice in list(targets.items())[: self.MAX_DOC_SCANS_PER_RUN]:
                try:
                    result = await scan_notice_document(client, notice)
                    async with AsyncSessionLocal() as db:
                        await save_scan_result(db, bid_ntce_no, bid_ntce_ord, result)
                        await db.commit()
                    scanned += 1
                except Exception:
                    logger.exception("Notice doc scan failed: %s-%s", bid_ntce_no, bid_ntce_ord)
                await asyncio.sleep(self.FETCH_PAUSE_SECONDS)
        if scanned:
            logger.info("Notice documents scanned: %d", scanned)
        return scanned


alert_scheduler = AlertScheduler()
