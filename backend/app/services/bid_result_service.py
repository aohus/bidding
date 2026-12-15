"""개찰결과 캐시 → API 폴백.

GET /bids/{no}/results 와 개찰결과 수집기(opening_result_collector)가 공유한다.

bid_opening_results.data 상태:
  data=NULL  → 마지막 API 호출 실패 (RESULT_ERROR_COOLDOWN_MINUTES 쿨다운)
  data=[]    → API 성공 but 결과 없음 (RESULT_RETRY_COOLDOWN_MINUTES 쿨다운)
  data=[...] → 유효한 결과 (API 호출 없이 반환)
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from app.models.bid import BidNotice, BidOpeningResult
from app.schemas.bid import BidResultItem
from app.services.narajangter import narajangter_service

logger = logging.getLogger(__name__)

KST = ZoneInfo("Asia/Seoul")
RESULT_PREOPEN_WINDOW_MINUTES = 30
RESULT_RETRY_COOLDOWN_MINUTES = 10
RESULT_ERROR_COOLDOWN_MINUTES = 3
RESULT_API_PAGE_SIZE = 100
RESULT_API_MAX_PAGES = 20


def now_kst() -> datetime:
    return datetime.now(KST)


def parse_bid_datetime(dt_str: str | None) -> datetime | None:
    if not dt_str:
        return None

    clean = dt_str.replace("-", "").replace(":", "").replace(" ", "")[:12]
    if len(clean) < 12:
        return None

    try:
        return datetime.strptime(clean, "%Y%m%d%H%M").replace(tzinfo=KST)
    except (ValueError, TypeError):
        return None


async def get_bid_open_datetime(
    db: AsyncSession,
    bid_ntce_no: str,
    bid_ntce_ord: str = "000",
) -> datetime | None:
    result = await db.execute(
        select(BidNotice.openg_dt).where(
            BidNotice.bid_ntce_no == bid_ntce_no,
            BidNotice.bid_ntce_ord == bid_ntce_ord,
        )
    )
    return parse_bid_datetime(result.scalar_one_or_none())


def can_attempt_bid_result_api(openg_dt: datetime | None, now: datetime) -> bool:
    if openg_dt is None:
        return True
    return now >= (openg_dt - timedelta(minutes=RESULT_PREOPEN_WINDOW_MINUTES))


async def safe_refresh_dashboard_for_notice(
    db: AsyncSession,
    bid_notice_no: str,
    bid_notice_ord: str,
) -> None:
    from app.services.bookmark_service import refresh_dashboard_for_notice

    try:
        async with db.begin_nested():
            await refresh_dashboard_for_notice(db, bid_notice_no, bid_notice_ord)
    except Exception:
        logger.warning(
            "bookmark_dashboard_refresh_for_notice_failed",
            extra={"bid_notice_no": bid_notice_no, "bid_notice_ord": bid_notice_ord},
            exc_info=True,
        )


def _age_seconds(fetched_at: datetime | None) -> float:
    if fetched_at is None:
        return 0.0
    utc = fetched_at if fetched_at.tzinfo else fetched_at.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - utc).total_seconds()


def _cached_items(cached: BidOpeningResult | None) -> list[dict[str, Any]] | None:
    """캐시로 응답 가능하면 결과 리스트, API 를 다시 불러야 하면 None."""
    if cached is None:
        return None
    if cached.data:
        return cached.data
    if cached.data is None:
        if _age_seconds(cached.fetched_at) < RESULT_ERROR_COOLDOWN_MINUTES * 60:
            return []
        return None
    if (
        cached.fetched_at is None
        or _age_seconds(cached.fetched_at) < RESULT_RETRY_COOLDOWN_MINUTES * 60
    ):
        return []
    return None


async def _fetch_all_pages(bid_ntce_no: str) -> list[dict[str, Any]]:
    all_items: list[BidResultItem] = []
    for page in range(1, RESULT_API_MAX_PAGES + 1):
        page_items = await narajangter_service.get_bid_opening_results(
            bid_ntce_no, pageNo=page, numOfRows=RESULT_API_PAGE_SIZE
        )
        if not page_items:
            break
        all_items.extend(page_items)
        if len(page_items) < RESULT_API_PAGE_SIZE:
            break
    else:
        logger.warning(
            "bid_result_pagination_limit_reached",
            extra={"bid_ntce_no": bid_ntce_no},
        )
    return [item.model_dump() for item in all_items]


async def _upsert_result(
    db: AsyncSession,
    bid_ntce_no: str,
    bid_ntce_ord: str,
    data: list[dict[str, Any]] | None,
) -> None:
    stmt = (
        pg_insert(BidOpeningResult)
        # clock_timestamp: now() 는 트랜잭션 시작 시각이라 API 페이징이 길면 커밋보다
        # 한참 이르게 찍혀, 개찰결과 알림 커서가 이 행을 건너뛸 수 있다.
        .values(
            bid_ntce_no=bid_ntce_no, bid_ntce_ord=bid_ntce_ord, data=data,
            fetched_at=func.clock_timestamp(),
        )
        .on_conflict_do_update(
            index_elements=["bid_ntce_no", "bid_ntce_ord"],
            set_={"data": data, "fetched_at": func.clock_timestamp()},
        )
    )
    await db.execute(stmt)
    await safe_refresh_dashboard_for_notice(db, bid_ntce_no, bid_ntce_ord)
    await db.commit()


async def get_or_fetch_opening_results(
    db: AsyncSession,
    bid_ntce_no: str,
    bid_ntce_ord: str = "000",
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """개찰결과 (BidResultItem dict 리스트). 캐시 → 쿨다운 → API 순으로 판단한다."""
    cached = (
        await db.execute(
            select(BidOpeningResult).where(
                BidOpeningResult.bid_ntce_no == bid_ntce_no,
                BidOpeningResult.bid_ntce_ord == bid_ntce_ord,
            )
        )
    ).scalar_one_or_none()

    items = _cached_items(cached)
    if items is not None:
        return items

    openg_dt = await get_bid_open_datetime(db, bid_ntce_no, bid_ntce_ord)
    if not can_attempt_bid_result_api(openg_dt, now or now_kst()):
        return (cached.data or []) if cached else []

    try:
        items = await _fetch_all_pages(bid_ntce_no)
        await _upsert_result(db, bid_ntce_no, bid_ntce_ord, items)
        return items
    except Exception as e:
        logger.error(
            "bid_result_fetch_failed",
            extra={"bid_ntce_no": bid_ntce_no, "error": str(e)},
            exc_info=True,
        )
        # 실패: data=NULL 저장 → 에러 쿨다운 (빈 결과 쿨다운과 분리)
        try:
            await _upsert_result(db, bid_ntce_no, bid_ntce_ord, None)
        except Exception:
            await db.rollback()
        return []
