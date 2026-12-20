"""추천 사정율 밴드 월간 재계산 스케줄러.

매월 1회(KST 새벽 RUN_HOUR_KST 시 이후 첫 점검) 실행한다. 재시작에도 안전하도록
'이번 달 계산 기록이 있는가'로 판단하며, 배포 직후 기록이 없으면 바로 한 번 계산한다.
"""
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

from app.core.config import settings
from app.db.database import AsyncSessionLocal
from app.services.bid_strategy_service import KST, get_active_band_row, run_monthly_band_update

logger = logging.getLogger(__name__)


def is_due(last_computed_at: Optional[datetime], now: datetime, run_hour: int) -> bool:
    local = now.astimezone(KST)
    if local.hour < run_hour:
        return False
    if last_computed_at is None:
        return True
    last = last_computed_at.astimezone(KST)
    return (last.year, last.month) < (local.year, local.month)


class BidStrategyScheduler:
    CHECK_INTERVAL_SECONDS = 6 * 3600
    RUN_HOUR_KST = 4
    # 실패 후 6시간마다 다시 돌면 빠진 예정가격 보강이 매번 API 한도를 쓴다.
    FAILURE_BACKOFF = timedelta(hours=24)

    def __init__(self) -> None:
        self.is_running = False
        self._lock = asyncio.Lock()
        self._last_failure_at: Optional[datetime] = None

    async def start(self) -> None:
        if self.is_running:
            return
        self.is_running = True
        logger.info("Strategy band scheduler started")
        while self.is_running:
            await self.run_if_due()
            await asyncio.sleep(self.CHECK_INTERVAL_SECONDS)

    async def stop(self) -> None:
        self.is_running = False
        logger.info("Strategy band scheduler stopped")

    async def run_if_due(self, now: Optional[datetime] = None) -> bool:
        now = now or datetime.now(KST)
        async with self._lock:
            if self._last_failure_at and now - self._last_failure_at < self.FAILURE_BACKOFF:
                return False
            try:
                async with AsyncSessionLocal() as db:
                    last = await get_active_band_row(db)
                    if not is_due(last.computed_at if last else None, now, self.RUN_HOUR_KST):
                        return False
                    await run_monthly_band_update(
                        db, now=now, max_reserve_fetches=settings.STRATEGY_BAND_MAX_RESERVE_FETCHES
                    )
                    self._last_failure_at = None
                    return True
            except Exception as exc:  # 백그라운드 잡: FAILURE_BACKOFF 뒤 재시도
                self._last_failure_at = now
                logger.error(f"strategy_band: monthly update failed: {exc}", exc_info=True)
                return False


bid_strategy_scheduler = BidStrategyScheduler()
