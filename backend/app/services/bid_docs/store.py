"""bid_notice_docs 저장/상태 판정."""
from datetime import timedelta

from sqlalchemy import and_, func, or_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bid import BidNoticeDoc
from app.services.bid_docs.scanner import DocScanResult

TERMINAL_STATUSES = ("ok", "no_doc", "unsupported")
MAX_SCAN_ATTEMPTS = 3
RETRY_AFTER = timedelta(minutes=30)
MAX_ERROR_LENGTH = 200


def is_terminal(doc=BidNoticeDoc):
    """더 이상 스캔하지 않는 상태 (성공/문서없음/추출불가/재시도 소진)."""
    return or_(
        doc.status.in_(TERMINAL_STATUSES),
        and_(doc.status == "failed", doc.attempts >= MAX_SCAN_ATTEMPTS),
    )


def is_settled_for_now(doc=BidNoticeDoc):
    """지금은 스캔하지 않아도 되는 상태 (종료 상태이거나 최근에 실패해 재시도 대기 중)."""
    return or_(is_terminal(doc), doc.scanned_at > func.now() - RETRY_AFTER)


async def save_scan_result(
    db: AsyncSession, bid_ntce_no: str, bid_ntce_ord: str, result: DocScanResult
) -> None:
    values = dict(
        status=result.status,
        text_compact=result.text_compact,
        source_file_nm=(result.source_file_nm or None) and result.source_file_nm[:500],
        error=(result.error or None) and result.error[:MAX_ERROR_LENGTH],
    )
    stmt = pg_insert(BidNoticeDoc).values(
        bid_ntce_no=bid_ntce_no, bid_ntce_ord=bid_ntce_ord, attempts=1, **values
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["bid_ntce_no", "bid_ntce_ord"],
        set_={**values, "attempts": BidNoticeDoc.attempts + 1, "scanned_at": func.now()},
    )
    await db.execute(stmt)
