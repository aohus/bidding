"""알림 대상 조회 API — 사용자 개인 서버가 X-API-Key 로 polling 한다.

발송(메일/메신저 등)은 호출 측 책임이다. 사용법: backend/docs/alerts-api.md
"""
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.api_key_auth import get_api_key_user
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.database import get_db
from app.models.user import User
from app.schemas.alert import (
    DeadlineAlertsResponse,
    NewBidAlertsResponse,
    OpeningResultAlertsResponse,
)
from app.services.alert_matcher import list_new_bid_alerts
from app.services.alert_service import (
    DATE_FMT,
    KST,
    list_deadline_alerts,
    list_opening_result_alerts,
    now_kst_strs,
)

ALERTS_RATE_LIMIT = 60  # 사용자당 분당 요청 수
ALERTS_RATE_WINDOW_SECONDS = 60
DEFAULT_PAGE_LIMIT = 100
MAX_PAGE_LIMIT = 200
DEFAULT_LOOKBACK_HOURS = 24
MAX_LOOKBACK_DAYS = 30
alerts_rate_limiter = SlidingWindowRateLimiter(ALERTS_RATE_LIMIT, ALERTS_RATE_WINDOW_SECONDS)


async def alerts_user(user: User = Depends(get_api_key_user)) -> User:
    if not alerts_rate_limiter.allow(str(user.user_id)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="요청이 너무 많습니다. 잠시 후 다시 시도하세요.",
        )
    return user


router = APIRouter(prefix="/alerts", tags=["Alerts"])


def _validate_date(value: str) -> str:
    try:
        datetime.strptime(value, DATE_FMT)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="date must be a valid YYYYMMDD",
        )
    return value


@router.get("/deadlines", response_model=DeadlineAlertsResponse)
async def get_deadline_alerts(
    date: Optional[str] = Query(default=None, pattern=r"^\d{8}$", description="기준일 YYYYMMDD (기본: 오늘 KST)"),
    user: User = Depends(alerts_user),
    db: AsyncSession = Depends(get_db),
):
    """투찰 완료 전 북마크의 마감 D-day(0) / D-1(1) 공고. 이미 마감된 공고는 제외."""
    now_str, today = now_kst_strs()
    target = _validate_date(date) if date else today
    items = await list_deadline_alerts(db, user.user_id, target, now_str)
    return DeadlineAlertsResponse(date=target, items=items)


def _resolve_since(since: Optional[datetime], now: datetime) -> datetime:
    """since 기본값 24시간 전, 최대 MAX_LOOKBACK_DAYS 일 전까지. tz 없으면 KST 로 본다."""
    if since is None:
        return now - timedelta(hours=DEFAULT_LOOKBACK_HOURS)
    if since.tzinfo is None:
        since = since.replace(tzinfo=KST)
    return max(since, now - timedelta(days=MAX_LOOKBACK_DAYS))


def _invalid_cursor() -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid cursor")


@router.get("/opening-results", response_model=OpeningResultAlertsResponse)
async def get_opening_result_alerts(
    cursor: Optional[str] = Query(default=None, max_length=300, description="직전 응답의 next_cursor"),
    since: Optional[datetime] = Query(default=None, description="cursor 가 없을 때 시작 시각 (ISO 8601, 기본 24시간 전)"),
    limit: int = Query(default=DEFAULT_PAGE_LIMIT, ge=1, le=MAX_PAGE_LIMIT),
    user: User = Depends(alerts_user),
    db: AsyncSession = Depends(get_db),
):
    """투찰완료 북마크 중 개찰결과가 새로 확보된 것 (내 순위·1순위 금액 포함)."""
    now = datetime.now(KST)
    try:
        items, next_cursor, has_more = await list_opening_result_alerts(
            db,
            user.user_id,
            since=_resolve_since(since, now),
            after=cursor,
            limit=limit,
            now=now,
        )
    except ValueError:
        raise _invalid_cursor()
    return OpeningResultAlertsResponse(items=items, next_cursor=next_cursor, has_more=has_more)


@router.get("/new-bids", response_model=NewBidAlertsResponse)
async def get_new_bid_alerts(
    cursor: Optional[str] = Query(default=None, max_length=300, description="직전 응답의 next_cursor"),
    since: Optional[datetime] = Query(default=None, description="cursor 가 없을 때 시작 시각 (ISO 8601, 기본 24시간 전)"),
    limit: int = Query(default=DEFAULT_PAGE_LIMIT, ge=1, le=MAX_PAGE_LIMIT),
    user: User = Depends(alerts_user),
    db: AsyncSession = Depends(get_db),
):
    """알림 켜진 저장검색에 새로 매칭된 공고 (같은 공고라도 검색별로 1건씩)."""
    now = datetime.now(KST)
    try:
        items, next_cursor, has_more = await list_new_bid_alerts(
            db,
            user.user_id,
            after=cursor,
            since=_resolve_since(since, now),
            limit=limit,
            now=now,
        )
    except ValueError:
        raise _invalid_cursor()
    return NewBidAlertsResponse(items=items, next_cursor=next_cursor, has_more=has_more)
