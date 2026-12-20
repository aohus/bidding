"""월간 밴드 재계산 스케줄러 — 실행 시점 판단."""
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.bid_strategy_scheduler import BidStrategyScheduler, is_due
from app.services.bid_strategy_service import KST

RUN_HOUR = 4


def kst(*args) -> datetime:
    return datetime(*args, tzinfo=KST)


class TestIsDue:
    def test_기록이_없으면_실행_시각_이후_바로_실행(self):
        assert is_due(None, kst(2026, 12, 20, 9), RUN_HOUR) is True

    def test_새벽_실행_시각_전에는_실행하지_않는다(self):
        assert is_due(None, kst(2027, 1, 1, 3), RUN_HOUR) is False

    def test_이번_달에_이미_계산했으면_건너뛴다(self):
        assert is_due(kst(2026, 12, 1, 4), kst(2026, 12, 20, 9), RUN_HOUR) is False

    def test_지난달_계산이면_새_달_새벽에_실행(self):
        assert is_due(kst(2026, 12, 1, 4), kst(2027, 1, 1, 4), RUN_HOUR) is True

    def test_연도가_바뀌어도_월_비교가_맞다(self):
        assert is_due(kst(2026, 12, 31, 23), kst(2027, 1, 2, 5), RUN_HOUR) is True


@pytest.mark.asyncio
class TestRunIfDue:
    async def test_실행_실패는_삼키고_다음_점검에서_재시도(self):
        scheduler = BidStrategyScheduler()
        session_cm = MagicMock()
        session_cm.__aenter__ = AsyncMock(return_value=MagicMock())
        session_cm.__aexit__ = AsyncMock(return_value=False)
        with patch("app.services.bid_strategy_scheduler.AsyncSessionLocal", return_value=session_cm), \
             patch("app.services.bid_strategy_scheduler.get_active_band_row", AsyncMock(return_value=None)), \
             patch("app.services.bid_strategy_scheduler.run_monthly_band_update",
                   AsyncMock(side_effect=RuntimeError("db down"))):
            assert await scheduler.run_if_due(kst(2026, 12, 20, 9)) is False

    async def test_이미_계산한_달에는_계산을_부르지_않는다(self):
        scheduler = BidStrategyScheduler()
        session_cm = MagicMock()
        session_cm.__aenter__ = AsyncMock(return_value=MagicMock())
        session_cm.__aexit__ = AsyncMock(return_value=False)
        run = AsyncMock()
        last = MagicMock(computed_at=kst(2026, 12, 1, 4))
        with patch("app.services.bid_strategy_scheduler.AsyncSessionLocal", return_value=session_cm), \
             patch("app.services.bid_strategy_scheduler.get_active_band_row", AsyncMock(return_value=last)), \
             patch("app.services.bid_strategy_scheduler.run_monthly_band_update", run):
            assert await scheduler.run_if_due(kst(2026, 12, 20, 9)) is False
        run.assert_not_called()


@pytest.mark.asyncio
async def test_실패하면_하루_동안은_다시_돌리지_않는다():
    scheduler = BidStrategyScheduler()
    session_cm = MagicMock()
    session_cm.__aenter__ = AsyncMock(return_value=MagicMock())
    session_cm.__aexit__ = AsyncMock(return_value=False)
    run = AsyncMock(side_effect=RuntimeError("db down"))
    with patch("app.services.bid_strategy_scheduler.AsyncSessionLocal", return_value=session_cm), \
         patch("app.services.bid_strategy_scheduler.get_active_band_row", AsyncMock(return_value=None)), \
         patch("app.services.bid_strategy_scheduler.run_monthly_band_update", run):
        await scheduler.run_if_due(kst(2026, 12, 20, 9))
        await scheduler.run_if_due(kst(2026, 12, 20, 15))   # 6시간 뒤 점검
        await scheduler.run_if_due(kst(2026, 12, 21, 10))   # 하루 지난 뒤

    assert run.await_count == 2
