"""신규공고 알림 matcher.

알림이 켜진 저장검색마다 '준비 완료' 공고를 평가해 alert_matches 에 (검색, 공고)
당 한 번만 기록한다. /alerts/new-bids 는 그 기록을 match_id 커서로 읽는다.

왜 공고 테이블을 created_at 커서로 바로 읽지 않는가:
  공고 행이 먼저 저장되고 참가가능지역·면허제한·공동도급의무지역은 나중에 저장된다.
  그 사이에 평가하면 '지역 정보 없음 = 통과' 탈출구 때문에 잘못 매칭되거나,
  업종 정보가 없어 빠진 공고를 커서가 지나쳐 영구 누락된다.
  → 동기화 윈도우가 마킹된(=지역·면허 수집 완료) 공고만 평가하고, 아직 매칭되지
    않은 공고는 MATCH_LOOKBACK 동안 매 주기 다시 평가한다.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Select, String, and_, case, exists, func, literal, or_, select
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.alert import AlertMatch
from app.models.bid import (
    BidJntcontrctDutyRgn,
    BidLicenseLimit,
    BidNotice,
    BidNoticeDoc,
    DataSyncLog,
)
from app.models.user import SavedSearch
from app.schemas.alert import AlertRules, NewBidAlert
from app.services.alert_cursor import decode_cursor, encode_cursor
from app.services.alert_service import KST, SETTLE_SECONDS, bid_summary
from app.services.bid_data_service import bid_data_service, escape_like
from app.services.bid_docs.store import is_settled_for_now, is_terminal
from app.services.bid_docs.text_extract import compact
from app.services.scheduler import build_search_params

logger = logging.getLogger(__name__)

DT_FMT = "%Y%m%d%H%M"
# 이 기간 안에 삽입된 공고만 평가한다 (미매칭 공고 재평가 범위).
MATCH_LOOKBACK = timedelta(days=7)
# rgst_dt 범위. 늦게 동기화(백필)된 과거 공고도 알림 대상에 포함한다.
RGST_LOOKBACK = timedelta(days=14)
# 윈도우 마킹이 이 시간 넘게 없으면 (수집 실패 등) 있는 데이터로 평가한다.
WINDOW_MARK_TIMEOUT = timedelta(hours=6)
# 공동도급의무지역(분리 데이터셋)은 일별 재시도로 늦게 채워질 수 있다.
SUB_DATASET_TIMEOUT = timedelta(hours=24)
# 공고문 스캔이 이 시간 안에 끝나지 않으면 doc_check="unverified" 로 알린다 (조용히 누락하지 않음).
DOC_SCAN_TIMEOUT = timedelta(hours=6)
DOC_PASSED = "passed"
DOC_UNVERIFIED = "unverified"
MAX_MATCHES_PER_SEARCH_RUN = 500


def _ilike_any(column, terms: list[str]):
    return or_(*[column.ilike(f"%{escape_like(t)}%", escape="\\") for t in terms])


def _window_marked(require_sub_datasets: bool):
    """rgst_dt 가 속한 시간별/일별 동기화 윈도우가 마킹됐는지 (PK 포인트 조회 2회)."""
    hour = func.left(BidNotice.rgst_dt, 10)
    day = func.left(BidNotice.rgst_dt, 8)
    conds = [
        or_(
            and_(
                DataSyncLog.sync_timestamp == func.concat(hour, "00"),
                DataSyncLog.window_end == func.concat(hour, "59"),
            ),
            and_(
                DataSyncLog.sync_timestamp == func.concat(day, "0000"),
                DataSyncLog.window_end == func.concat(day, "2359"),
            ),
        )
    ]
    if require_sub_datasets:
        conds.append(DataSyncLog.sub_datasets_synced.is_(True))
    return exists(select(DataSyncLog.sync_timestamp).where(*conds))


def _readiness_conditions(rules: AlertRules, now: datetime) -> list:
    conds = [
        or_(_window_marked(False), BidNotice.created_at <= now - WINDOW_MARK_TIMEOUT),
    ]
    if rules.jntcontrctAllowedRgns:
        conds.append(
            or_(_window_marked(True), BidNotice.created_at <= now - SUB_DATASET_TIMEOUT)
        )
    return conds


def _notice_key(model):
    return and_(
        model.bid_ntce_no == BidNotice.bid_ntce_no,
        model.bid_ntce_ord == BidNotice.bid_ntce_ord,
    )


def _rule_conditions(rules: AlertRules) -> list:
    conds = []
    main = BidNotice.main_cnsty_nm

    if rules.mainCnstyExclude:
        conds.append(or_(main.is_(None), ~_ilike_any(main, rules.mainCnstyExclude)))

    include = []
    if rules.mainCnstyInclude:
        include.append(_ilike_any(main, rules.mainCnstyInclude))
    if rules.industryInclude:
        lic = aliased(BidLicenseLimit)
        include.append(
            exists(
                select(lic.bid_ntce_no).where(
                    _notice_key(lic),
                    or_(
                        _ilike_any(lic.lcns_lmt_nm, rules.industryInclude),
                        _ilike_any(lic.permsn_indstryty_list, rules.industryInclude),
                    ),
                )
            )
        )
    if include:
        conds.append(or_(*include))

    if rules.jntcontrctAllowedRgns:
        duty = aliased(BidJntcontrctDutyRgn)
        has_duty = exists(select(duty.bid_ntce_no).where(_notice_key(duty)))
        allowed = aliased(BidJntcontrctDutyRgn)
        has_allowed = exists(
            select(allowed.bid_ntce_no).where(
                _notice_key(allowed),
                or_(*[
                    allowed.jntcontrct_duty_rgn_nm.ilike(f"{escape_like(r)}%", escape="\\")
                    for r in rules.jntcontrctAllowedRgns
                ]),
            )
        )
        conds.append(or_(~has_duty, has_allowed))
    return conds


def _not_yet_matched(search_id: UUID):
    return ~exists(
        select(AlertMatch.match_id).where(
            AlertMatch.search_id == search_id,
            AlertMatch.bid_ntce_no == BidNotice.bid_ntce_no,
            AlertMatch.bid_ntce_ord == BidNotice.bid_ntce_ord,
        )
    )


def _doc_exists(*conds):
    doc = aliased(BidNoticeDoc)
    return exists(select(doc.bid_ntce_no).where(_notice_key(doc), *[c(doc) for c in conds]))


def _doc_check_column(rules: AlertRules, now: datetime):
    """본문 규칙(excludeDocKeywords) 의 결과 컬럼과 추가 조건.

    - 스캔 성공(ok) 본문에 키워드가 있으면 제외
    - 스캔이 끝날 때까지 보류, DOC_SCAN_TIMEOUT 이 지나면 "unverified" 로 통과
    """
    if not rules.excludeDocKeywords:
        return literal(None, type_=String), []

    keywords = [k for k in (compact(kw) for kw in rules.excludeDocKeywords) if k]
    scanned_ok = _doc_exists(lambda d: d.status == "ok")
    has_keyword = _doc_exists(
        lambda d: d.status == "ok",
        lambda d: or_(*[func.strpos(d.text_compact, k) > 0 for k in keywords]),
    )
    ready = or_(
        _doc_exists(is_terminal),
        BidNotice.created_at <= now - DOC_SCAN_TIMEOUT,
    )
    column = case((scanned_ok, DOC_PASSED), else_=DOC_UNVERIFIED)
    return column, [ready, ~has_keyword]


async def _base_query(db: AsyncSession, search: SavedSearch, now: datetime) -> Select:
    """저장검색 필터 + 평가 범위(알림 켠 이후·MATCH_LOOKBACK 이내) 만 적용한 select(BidNotice)."""
    now_kst = now.astimezone(KST)
    params = build_search_params(
        search.filters,
        (now_kst - RGST_LOOKBACK).strftime(DT_FMT),
        now_kst.strftime(DT_FMT),
    )
    created_after = max(search.alert_enabled_at, now - MATCH_LOOKBACK)
    query, _ = await bid_data_service.build_filtered_query(
        db, params, search.user_id, created_after=created_after
    )
    return query


async def _candidate_query(
    db: AsyncSession, search: SavedSearch, rules: AlertRules, now: datetime
) -> Select:
    query = await _base_query(db, search, now)
    doc_check, doc_conds = _doc_check_column(rules, now)
    return (
        query.where(
            *_readiness_conditions(rules, now),
            *_rule_conditions(rules),
            *doc_conds,
            _not_yet_matched(search.search_id),
        )
        .with_only_columns(
            literal(search.search_id, type_=PG_UUID(as_uuid=True)),
            literal(search.user_id, type_=PG_UUID(as_uuid=True)),
            BidNotice.bid_ntce_no,
            BidNotice.bid_ntce_ord,
            doc_check,
        )
        .order_by(BidNotice.created_at, BidNotice.bid_ntce_no, BidNotice.bid_ntce_ord)
        .limit(MAX_MATCHES_PER_SEARCH_RUN)
    )


async def list_doc_scan_targets(
    db: AsyncSession, search: SavedSearch, now: datetime, limit: int
) -> list[BidNotice]:
    """본문 규칙이 있는 저장검색의 후보 중 공고문 스캔이 필요한 공고.

    다운로드를 줄이려고 본문 외 조건(검색 필터·개인 규칙)을 먼저 통과한 공고만 고른다.
    윈도우 준비 여부는 보지 않는다 (스캔을 미리 끝내 알림 지연을 줄인다).
    """
    rules = parse_rules(search)
    if rules is None or not rules.excludeDocKeywords or search.alert_enabled_at is None:
        return []
    query = await _base_query(db, search, now)
    query = query.where(
        *_rule_conditions(rules),
        _not_yet_matched(search.search_id),
        ~_doc_exists(is_settled_for_now),
    )
    result = await db.execute(query.order_by(BidNotice.created_at).limit(limit))
    return list(result.scalars().all())


def parse_rules(search: SavedSearch) -> Optional[AlertRules]:
    try:
        return AlertRules.model_validate(search.alert_rules or {})
    except ValidationError:
        logger.warning("Invalid alert_rules on saved search %s, skipped", search.search_id)
        return None


async def match_search(db: AsyncSession, search: SavedSearch, now: datetime) -> int:
    """한 저장검색의 신규 매칭을 alert_matches 에 기록한다 (커밋은 호출 측). 기록 건수 반환."""
    if not search.alert_enabled or search.alert_enabled_at is None:
        return 0
    rules = parse_rules(search)
    if rules is None:
        return 0

    candidates = await _candidate_query(db, search, rules, now)
    stmt = (
        pg_insert(AlertMatch)
        .from_select(["search_id", "user_id", "bid_ntce_no", "bid_ntce_ord", "doc_check"], candidates)
        .on_conflict_do_nothing(index_elements=["search_id", "bid_ntce_no", "bid_ntce_ord"])
    )
    result = await db.execute(stmt)
    return result.rowcount or 0


async def list_alert_enabled_searches(db: AsyncSession) -> list[SavedSearch]:
    result = await db.execute(
        select(SavedSearch).where(
            SavedSearch.alert_enabled.is_(True),
            SavedSearch.alert_enabled_at.isnot(None),
        )
    )
    return list(result.scalars().all())


async def list_new_bid_alerts(
    db: AsyncSession,
    user_id: UUID,
    *,
    after: Optional[str],
    since: datetime,
    limit: int,
    now: datetime,
) -> tuple[list[NewBidAlert], Optional[str], bool]:
    """(items, next_cursor, has_more). after 가 있으면 since 는 무시한다."""
    query = (
        select(AlertMatch, SavedSearch.search_name, BidNotice)
        .join(SavedSearch, SavedSearch.search_id == AlertMatch.search_id)
        .join(
            BidNotice,
            and_(
                BidNotice.bid_ntce_no == AlertMatch.bid_ntce_no,
                BidNotice.bid_ntce_ord == AlertMatch.bid_ntce_ord,
            ),
        )
        .where(
            AlertMatch.user_id == user_id,
            SavedSearch.alert_enabled.is_(True),
            AlertMatch.matched_at <= now - timedelta(seconds=SETTLE_SECONDS),
        )
    )
    if after:
        (after_id,) = decode_cursor(after, 1)
        if not isinstance(after_id, int) or isinstance(after_id, bool):
            raise ValueError("invalid cursor")
        query = query.where(AlertMatch.match_id > after_id)
    else:
        query = query.where(AlertMatch.matched_at > since)

    rows = (await db.execute(query.order_by(AlertMatch.match_id).limit(limit + 1))).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    if not rows:
        return [], after, False
    items = [
        NewBidAlert(
            search_id=match.search_id,
            search_name=search_name,
            matched_at=match.matched_at,
            doc_check=match.doc_check,
            bid=bid_summary(notice),
        )
        for match, search_name, notice in rows
    ]
    return items, encode_cursor(rows[-1][0].match_id), has_more
