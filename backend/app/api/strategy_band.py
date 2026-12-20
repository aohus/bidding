"""추천 사정율 밴드 조회 — 계산기가 추천 투찰금액을 만들 때 쓴다."""
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.services.bid_strategy_math import DEFAULT_BAND
from app.services.bid_strategy_service import get_active_band_row

router = APIRouter(prefix="/bids/strategy-band", tags=["Strategy Band"])


class StrategyBandResponse(BaseModel):
    low_ratio: float = Field(..., description="밴드 하단 (예비가격 범위 R 대비 비율)")
    high_ratio: float = Field(..., description="밴드 상단 (R 대비 비율)")
    target_ratio: float = Field(..., description="목표 (R 대비 비율). 사정율 = 1 + ratio × R / 100")
    source: Literal["computed", "default"]
    computed_at: Optional[datetime] = None
    sample_bids: Optional[int] = None
    current_edge: Optional[float] = Field(None, description="현재 밴드 낙찰확률 ÷ 공정몫(1/N)")
    center_edge: Optional[float] = Field(None, description="사정율 100% 부근 투찰의 낙찰확률 ÷ 공정몫")


@router.get("", response_model=StrategyBandResponse)
async def get_strategy_band(db: AsyncSession = Depends(get_db)) -> StrategyBandResponse:
    row = await get_active_band_row(db)
    if row is None:
        return StrategyBandResponse(
            low_ratio=DEFAULT_BAND.low, high_ratio=DEFAULT_BAND.high,
            target_ratio=DEFAULT_BAND.target, source="default",
        )
    return StrategyBandResponse(
        low_ratio=row.low_ratio, high_ratio=row.high_ratio, target_ratio=row.target_ratio,
        source="computed", computed_at=row.computed_at, sample_bids=row.sample_bids,
        current_edge=row.active_edge, center_edge=row.center_edge,
    )
