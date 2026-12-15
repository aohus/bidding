"""알림 pull API 조회 로직 (마감 임박, 개찰결과).

알림 발송은 사용자 개인 서버가 담당한다. 여기서는 '알릴 대상' 만 계산한다.
"""
from datetime import datetime, timedelta
from typing import Any, Optional, Sequence
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, exists, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bid import BidNotice, BidOpeningResult
from app.models.user import BookmarkDashboardItem, UserBookmark
from app.schemas.alert import BidSummary, DeadlineAlert, OpeningResultAlert
from app.services.alert_cursor import decode_cursor, encode_cursor

KST = ZoneInfo("Asia/Seoul")
DATE_FMT = "%Y%m%d"
BID_COMPLETED = "bid_completed"
# 커서가 아직 커밋되지 않은(더 이른 시각의) 행을 건너뛰지 않도록, 이 시간보다
# 최근에 확보된 결과는 다음 호출로 미룬다.
SETTLE_SECONDS = 60


def now_kst_strs() -> tuple[str, str]:
    """(현재 YYYYMMDDHHMM, 오늘 YYYYMMDD) — KST."""
    now = datetime.now(KST)
    return now.strftime("%Y%m%d%H%M"), now.strftime(DATE_FMT)


def bid_summary(notice: BidNotice) -> BidSummary:
    data: dict[str, Any] = notice.data or {}
    return BidSummary(
        bid_ntce_no=notice.bid_ntce_no,
        bid_ntce_ord=notice.bid_ntce_ord,
        bid_ntce_nm=data.get("bidNtceNm"),
        ntce_instt_nm=data.get("ntceInsttNm"),
        dminstt_nm=data.get("dminsttNm"),
        presmpt_prce=notice.presmpt_prce,
        main_cnsty_nm=notice.main_cnsty_nm,
        rgst_dt=notice.rgst_dt,
        bid_close_dt=notice.bid_close_dt,
        openg_dt=notice.openg_dt,
        detail_url=data.get("bidNtceDtlUrl"),
    )


def _bookmark_ord():
    return func.coalesce(func.nullif(UserBookmark.bid_notice_ord, ""), "000")


def _bookmark_notice_join():
    return and_(
        BidNotice.bid_ntce_no == UserBookmark.bid_notice_no,
        BidNotice.bid_ntce_ord == _bookmark_ord(),
    )


def _has_opening_results(result_model=BidOpeningResult):
    # 에러 캐시는 JSON 'null' 스칼라로 저장되므로 배열인지 먼저 확인한다.
    # (CASE 로 감싸야 PostgreSQL 이 스칼라에 jsonb_array_length 를 평가하지 않는다)
    return case(
        (func.jsonb_typeof(result_model.data) == "array", func.jsonb_array_length(result_model.data) > 0),
        else_=False,
    )


async def list_deadline_alerts(
    db: AsyncSession,
    user_id: UUID,
    date_str: str,
    now_str: str,
) -> Sequence[DeadlineAlert]:
    """투찰 완료 전 북마크 중 date_str 당일(D-day) / 다음날(D-1) 마감인 공고.

    이미 마감 시각(now_str)이 지난 공고는 알릴 의미가 없으므로 제외한다.
    """
    next_day = (datetime.strptime(date_str, DATE_FMT) + timedelta(days=1)).strftime(DATE_FMT)
    close_day = func.left(BidNotice.bid_close_dt, 8)
    result = await db.execute(
        select(UserBookmark, BidNotice)
        .join(BidNotice, _bookmark_notice_join())
        .where(
            UserBookmark.user_id == user_id,
            UserBookmark.status != BID_COMPLETED,
            close_day.in_([date_str, next_day]),
            BidNotice.bid_close_dt > now_str,
        )
        .order_by(BidNotice.bid_close_dt, BidNotice.bid_ntce_no)
    )
    return [
        DeadlineAlert(
            d_day=0 if notice.bid_close_dt[:8] == date_str else 1,
            bookmark_id=bookmark.bookmark_id,
            notes=bookmark.notes,
            bid=bid_summary(notice),
        )
        for bookmark, notice in result.all()
    ]


def _opening_summary(bookmark: UserBookmark, notice: Optional[BidNotice]) -> BidSummary:
    if notice is not None:
        return bid_summary(notice)
    return BidSummary(
        bid_ntce_no=bookmark.bid_notice_no,
        bid_ntce_ord=bookmark.bid_notice_ord or "000",
        bid_ntce_nm=bookmark.bid_notice_name,
    )


def _opening_alert(bookmark, notice, fetched_at, dashboard) -> OpeningResultAlert:
    rank = dashboard.rank_value if dashboard else None
    return OpeningResultAlert(
        bookmark_id=bookmark.bookmark_id,
        result_at=fetched_at,
        my_bid_price=dashboard.actual_bid_price if dashboard else None,
        my_bid_rate=dashboard.bid_rate if dashboard else None,
        my_rank=rank,
        is_winner=rank == 1,
        total_bidders=dashboard.total_bidders if dashboard else None,
        winning_bid_price=dashboard.winning_bid_price if dashboard else None,
        winning_bid_rate=dashboard.winning_bid_rate if dashboard else None,
        bid=_opening_summary(bookmark, notice),
    )


def decode_opening_cursor(cursor: str) -> tuple[datetime, UUID]:
    """형식이 틀리면 ValueError."""
    ts, key = decode_cursor(cursor, 2)
    try:
        return datetime.fromisoformat(ts), UUID(key)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid cursor") from exc


async def list_opening_result_alerts(
    db: AsyncSession,
    user_id: UUID,
    *,
    since: datetime,
    after: Optional[str],
    limit: int,
    now: datetime,
) -> tuple[list[OpeningResultAlert], Optional[str], bool]:
    """투찰완료 북마크 중 개찰결과가 확보된 것. (items, next_cursor, has_more).

    커서 = (알림 시각, bookmark_id). after 가 있으면 since 는 무시한다.
    """
    r = BidOpeningResult
    # 알림 시각: 결과 확보와 투찰완료 전환 중 늦은 쪽 (GREATEST 는 NULL 을 무시).
    # 결과가 먼저 있고 나중에 투찰완료로 바꾼 북마크도 커서에서 빠지지 않게 한다.
    alert_at = func.greatest(r.fetched_at, UserBookmark.bid_completed_at)
    query = (
        select(UserBookmark, BidNotice, r.fetched_at, BookmarkDashboardItem, alert_at)
        .join(r, and_(r.bid_ntce_no == UserBookmark.bid_notice_no, r.bid_ntce_ord == _bookmark_ord()))
        .outerjoin(BidNotice, _bookmark_notice_join())
        .outerjoin(
            BookmarkDashboardItem,
            BookmarkDashboardItem.bookmark_id == UserBookmark.bookmark_id,
        )
        .where(
            UserBookmark.user_id == user_id,
            UserBookmark.status == BID_COMPLETED,
            _has_opening_results(r),
            alert_at <= now - timedelta(seconds=SETTLE_SECONDS),
        )
    )
    if after:
        after_ts, after_id = decode_opening_cursor(after)
        query = query.where(tuple_(alert_at, UserBookmark.bookmark_id) > tuple_(after_ts, after_id))
    else:
        query = query.where(alert_at > since)

    rows = (
        await db.execute(query.order_by(alert_at, UserBookmark.bookmark_id).limit(limit + 1))
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    if not rows:
        return [], after, False
    items = [_opening_alert(*row[:4]) for row in rows]
    last_alert_at, last_id = rows[-1][4], rows[-1][0].bookmark_id
    return items, encode_cursor(last_alert_at.isoformat(), str(last_id)), has_more


async def list_pending_result_targets(
    db: AsyncSession,
    *,
    now_str: str,
    oldest_str: str,
    limit: int,
) -> list[tuple[str, str]]:
    """개찰결과 수집기 대상: 투찰완료 북마크 중 개찰시각이 지났는데 결과가 없는 공고.

    개찰일시가 [oldest_str, now_str] 인 것만, 최근 개찰 순.
    """
    has_result = exists(
        select(BidOpeningResult.bid_ntce_no).where(
            BidOpeningResult.bid_ntce_no == BidNotice.bid_ntce_no,
            BidOpeningResult.bid_ntce_ord == BidNotice.bid_ntce_ord,
            _has_opening_results(),
        )
    )
    result = await db.execute(
        select(BidNotice.bid_ntce_no, BidNotice.bid_ntce_ord)
        .join(UserBookmark, _bookmark_notice_join())
        .where(
            UserBookmark.status == BID_COMPLETED,
            BidNotice.openg_dt <= now_str,
            BidNotice.openg_dt >= oldest_str,
            ~has_result,
        )
        .group_by(BidNotice.bid_ntce_no, BidNotice.bid_ntce_ord, BidNotice.openg_dt)
        .order_by(BidNotice.openg_dt.desc(), BidNotice.bid_ntce_no)
        .limit(limit)
    )
    return [(no, ord_) for no, ord_ in result.all()]
