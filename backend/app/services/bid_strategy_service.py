"""월간 추천 사정율 밴드 재계산 — DB 표본 조회, 예정가격 보강, 판단 결과 저장.

표본: 최근 WINDOW_MONTHS 개월 개찰 공고 중 개찰결과 캐시(투찰자 전원)·기초금액·예정가격이
모두 있는 공고. 앱 사용자(사업자번호 등록)의 투찰은 경쟁자에서 뺀다.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bid import BidStrategyBand
from app.models.user import User
from app.services.bid_data_service import bid_data_service
from app.services.bid_strategy_math import (
    DEFAULT_BAND,
    Band,
    BandDecision,
    RawBid,
    decide_band,
    to_sample_bid,
)
from app.services.narajangter import RateLimitError
from app.services.reserve_price_backfill import fetch_reserve_price_with_fallback

logger = logging.getLogger(__name__)

KST = ZoneInfo("Asia/Seoul")
WINDOW_MONTHS = 6
MIN_SAMPLE_BIDS = 200
SWITCH_MARGIN = 1.15
RESERVE_FETCH_PAUSE_SECONDS = 0.5
RESERVE_FILL_DELAY = timedelta(days=1)   # 막 개찰한 공고는 예정가격이 아직 안 나왔을 수 있다
A_VALUE_KEYS = ("sftyMngcst", "sftyChckMngcst", "rtrfundNon", "mrfnHealthInsrprm",
                "npnInsrprm", "odsnLngtrmrcprInsrprm", "envCnsrvcst")

ReserveFetcher = Callable[[str, Optional[str], str, str], Awaitable[tuple[Optional[dict], str, int]]]


def _num(value) -> float:
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return 0.0


def a_value_from_basis(data: dict) -> float:
    """기초금액 API 항목의 A값 (프론트 bidCalculations.parseA 와 같은 규칙)."""
    total = sum(_num(data.get(k)) for k in A_VALUE_KEYS)
    if data.get("qltyMngcstAObjYn") == "Y":
        total += _num(data.get("qltyMngcst"))
    if data.get("smkpAmtYn") == "Y":
        total += _num(data.get("smkpAmt"))
    return total


def window_bounds(now: datetime, months: int = WINDOW_MONTHS) -> tuple[str, str]:
    """[now - months, now] 를 개찰일시 문자열(YYYYMMDDHHMM) 범위로."""
    local = now.astimezone(KST)
    month_index = local.year * 12 + (local.month - 1) - months
    start = local.replace(year=month_index // 12, month=month_index % 12 + 1, day=1, hour=0, minute=0)
    return start.strftime("%Y%m%d%H%M"), local.strftime("%Y%m%d%H%M")


# 표본 조건(기초금액·하한율·비어있지 않은 개찰결과)을 갖춘 공고만 보강한다.
# 늘 빈 응답인 공고가 매달 같은 순서로 한도를 독점하지 않게 무작위 순서로 고른다.
# 에러 캐시(JSON 'null')가 섞여 있어 배열 함수는 CASE 로 감싼다 (AND 평가 순서는 보장되지 않음).
_MISSING_RESERVE_SQL = text("""
    SELECT n.bid_ntce_no, n.bid_ntce_ord, n.openg_dt, ba.bid_type AS hint_type
    FROM bid_opening_results r
    JOIN bid_notices n ON n.bid_ntce_no = r.bid_ntce_no AND n.bid_ntce_ord = r.bid_ntce_ord
    JOIN LATERAL (
        SELECT bid_type FROM bid_basis_amounts ba
        WHERE ba.bid_ntce_no = n.bid_ntce_no AND ba.bid_ntce_ord = n.bid_ntce_ord
        ORDER BY ba.fetched_at DESC LIMIT 1
    ) ba ON true
    WHERE CASE WHEN jsonb_typeof(r.data) = 'array' THEN jsonb_array_length(r.data) > 0 ELSE false END
      AND n.data->>'sucsfbidLwltRate' IS NOT NULL
      AND n.openg_dt BETWEEN :window_from AND :fill_until
      AND NOT EXISTS (
          SELECT 1 FROM bid_reserve_prices rp
          WHERE rp.bid_ntce_no = n.bid_ntce_no AND rp.bid_ntce_ord = n.bid_ntce_ord
            AND rp.plnprc IS NOT NULL
      )
    ORDER BY random()
    LIMIT :limit
""")

# 투찰자 전원 JSON 을 그대로 올리면 6개월치가 수백 MB 라(운영 컨테이너 512MB),
# 필요한 세 필드만 [금액, 비고, 사업자번호] 배열로 뽑고 스트리밍으로 한 건씩 처리한다.
_SAMPLE_SQL = text("""
    SELECT CASE WHEN jsonb_typeof(r.data) = 'array' THEN (
               SELECT jsonb_agg(jsonb_build_array(e->>'bidprcAmt', e->>'rmrk', e->>'prcbdrBizno'))
               FROM jsonb_array_elements(r.data) e
           ) END AS opening,
           n.data->>'sucsfbidLwltRate' AS lower_rate,
           ba.data AS basis,
           rp.bssamt, rp.plnprc
    FROM bid_opening_results r
    JOIN bid_notices n ON n.bid_ntce_no = r.bid_ntce_no AND n.bid_ntce_ord = r.bid_ntce_ord
    JOIN LATERAL (
        SELECT data FROM bid_basis_amounts ba
        WHERE ba.bid_ntce_no = r.bid_ntce_no AND ba.bid_ntce_ord = r.bid_ntce_ord
        ORDER BY ba.fetched_at DESC LIMIT 1
    ) ba ON true
    JOIN LATERAL (
        SELECT bssamt, plnprc FROM bid_reserve_prices rp
        WHERE rp.bid_ntce_no = r.bid_ntce_no AND rp.bid_ntce_ord = r.bid_ntce_ord
          AND rp.plnprc IS NOT NULL
        ORDER BY rp.fetched_at DESC LIMIT 1
    ) rp ON true
    WHERE jsonb_typeof(r.data) = 'array'
      AND n.openg_dt BETWEEN :window_from AND :window_to
""")


async def fill_missing_reserve_prices(
    db: AsyncSession,
    window_from: str,
    fill_until: str,
    max_calls: int,
    fetcher: ReserveFetcher = fetch_reserve_price_with_fallback,
) -> dict:
    """개찰결과는 있는데 예정가격이 없는 공고를 API 로 보강 (호출 상한 max_calls)."""
    stats = {"pending": 0, "saved": 0, "calls": 0, "errors": 0, "rate_limited": False}
    if max_calls <= 0:
        return stats
    rows = (await db.execute(_MISSING_RESERVE_SQL, {
        "window_from": window_from, "fill_until": fill_until, "limit": max_calls,
    })).all()
    await db.commit()  # 외부 호출 동안 트랜잭션을 열어 두지 않는다
    stats["pending"] = len(rows)
    for bid_ntce_no, bid_ntce_ord, openg_dt, hint_type in rows:
        if stats["calls"] >= max_calls:
            break
        try:
            item, used_type, calls = await fetcher(bid_ntce_no, bid_ntce_ord, hint_type or "cnstwk", openg_dt)
        except RateLimitError:
            stats["rate_limited"] = True
            logger.warning("strategy_band: reserve price fetch rate-limited, stopping")
            break
        except Exception as exc:  # 한 건 실패가 월간 계산 전체를 막지 않게
            stats["errors"] += 1
            logger.warning(f"strategy_band: reserve price fetch failed for {bid_ntce_no}: {exc}")
            continue
        stats["calls"] += calls
        try:
            if await bid_data_service.save_reserve_price(db, bid_ntce_no, bid_ntce_ord, used_type, item):
                stats["saved"] += 1
        except SQLAlchemyError as exc:
            await db.rollback()
            stats["errors"] += 1
            logger.warning(f"strategy_band: reserve price save failed for {bid_ntce_no}: {exc}")
        await asyncio.sleep(RESERVE_FETCH_PAUSE_SECONDS)
    return stats


def _raw_bid(row) -> Optional[RawBid]:
    basis = row.basis or {}
    range_pct = abs(_num(basis.get("rsrvtnPrceRngBgnRate")))
    bidders = tuple(
        (_num(amount), rmrk or "", (biz or "").replace("-", ""))
        for amount, rmrk, biz in (row.opening or [])
    )
    raw = RawBid(
        basis=_num(row.bssamt) or _num(basis.get("bssamt")),
        planned=_num(row.plnprc),
        a_value=a_value_from_basis(basis),
        lower_rate=_num(row.lower_rate) / 100,
        range_pct=range_pct,
        bidders=tuple(b for b in bidders if b[0] > 0),
    )
    return raw if raw.bidders else None


async def load_sample(db: AsyncSession, window_from: str, window_to: str) -> list:
    exclude = {
        biz.replace("-", "")
        for (biz,) in (await db.execute(select(User.business_number))).all()
        if biz
    }
    result = await db.stream(_SAMPLE_SQL, {"window_from": window_from, "window_to": window_to})
    samples = []
    async for row in result:
        raw = _raw_bid(row)
        sample = to_sample_bid(raw, exclude_biz=exclude) if raw else None
        if sample is not None:
            samples.append(sample)
    return samples


async def get_active_band_row(db: AsyncSession) -> Optional[BidStrategyBand]:
    result = await db.execute(
        select(BidStrategyBand).order_by(BidStrategyBand.computed_at.desc(), BidStrategyBand.id.desc()).limit(1)
    )
    return result.scalars().first()


def _band_of(row: Optional[BidStrategyBand]) -> Band:
    if row is None:
        return DEFAULT_BAND
    return Band(low=row.low_ratio, high=row.high_ratio, target=row.target_ratio)


async def run_monthly_band_update(
    db: AsyncSession,
    *,
    now: Optional[datetime] = None,
    max_reserve_fetches: int = 300,
    min_sample: int = MIN_SAMPLE_BIDS,
    margin: float = SWITCH_MARGIN,
    fetcher: ReserveFetcher = fetch_reserve_price_with_fallback,
) -> BidStrategyBand:
    now = now or datetime.now(KST)
    window_from, window_to = window_bounds(now)
    fill_until = (now.astimezone(KST) - RESERVE_FILL_DELAY).strftime("%Y%m%d%H%M")
    reserve_stats = await fill_missing_reserve_prices(db, window_from, fill_until, max_reserve_fetches, fetcher)
    samples = await load_sample(db, window_from, window_to)
    current = _band_of(await get_active_band_row(db))
    decision: BandDecision = decide_band(samples, current, min_sample=min_sample, margin=margin)

    row = BidStrategyBand(
        window_from=window_from,
        window_to=window_to,
        sample_bids=decision.sample_bids,
        low_ratio=decision.band.low,
        high_ratio=decision.band.high,
        target_ratio=decision.band.target,
        applied=decision.applied,
        active_edge=decision.active_edge,
        best_low_ratio=decision.best.low if decision.best else None,
        best_high_ratio=decision.best.high if decision.best else None,
        best_edge=decision.best_edge,
        center_edge=decision.center_edge,
        report={"segments": decision.segments, "reserve_fetch": reserve_stats,
                "previous_band": asdict(current), "min_sample": min_sample, "margin": margin},
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    logger.info(
        f"strategy_band: window {window_from}~{window_to} sample={decision.sample_bids} "
        f"applied={decision.applied} band=({decision.band.low:.4f},{decision.band.high:.4f}) "
        f"edge={decision.active_edge} center={decision.center_edge}"
    )
    return row
