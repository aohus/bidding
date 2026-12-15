from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.db.database import Base


class AlertMatch(Base):
    """저장검색(알림 on) 에 매칭된 신규공고. (검색, 공고) 당 한 번만 기록된다.

    /alerts/new-bids 는 match_id 커서로 이 테이블을 읽는다.
    """
    __tablename__ = "alert_matches"
    __table_args__ = (
        UniqueConstraint("search_id", "bid_ntce_no", "bid_ntce_ord", name="uq_alert_matches_search_notice"),
        Index("ix_alert_matches_user_match", "user_id", "match_id"),
    )

    match_id = Column(BigInteger, primary_key=True, autoincrement=True)
    search_id = Column(
        UUID(as_uuid=True),
        ForeignKey("saved_searches.search_id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id = Column(UUID(as_uuid=True), nullable=False)
    bid_ntce_no = Column(String(50), nullable=False)
    bid_ntce_ord = Column(String(10), nullable=False)
    # None: 본문 규칙 없음 / "passed": 공고문 확인 후 통과 / "unverified": 공고문 확인 실패·시간초과
    doc_check = Column(String(20), nullable=True)
    matched_at = Column(DateTime(timezone=True), nullable=False, server_default=func.clock_timestamp())
