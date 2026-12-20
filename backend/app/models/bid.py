import uuid

from app.db.database import Base
from sqlalchemy import Boolean, Column, DateTime, Float, Index, Integer, PrimaryKeyConstraint, String, BigInteger, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.sql import func
from sqlalchemy.sql.expression import false as sa_false


class BidNotice(Base):
    """입찰공고 데이터 - API에서 가져온 공고 정보를 DB에 저장"""
    __tablename__ = "bid_notices"
    __table_args__ = (
        Index('ix_bid_notices_rgst_dt', 'rgst_dt'),
        Index('ix_bid_notices_openg_dt', 'openg_dt'),
        Index('ix_bid_notices_bid_close_dt', 'bid_close_dt'),
        Index('ix_bid_notices_created_at', 'created_at'),
    )

    bid_ntce_no = Column(String(50), primary_key=True)
    bid_ntce_ord = Column(String(10), primary_key=True)
    rgst_dt = Column(String(14))         # 등록일시 normalized YYYYMMDDHHMM
    openg_dt = Column(String(14))        # 개찰일시 normalized YYYYMMDDHHMM
    bid_close_dt = Column(String(14))    # 입찰마감일시 normalized YYYYMMDDHHMM
    presmpt_prce = Column(BigInteger)    # 추정가격 (숫자)
    main_cnsty_nm = Column(String(200))  # 주공종명
    data = Column(JSONB, nullable=False) # 전체 BidItem 데이터
    fetched_at = Column(DateTime(timezone=True), server_default=func.now())  # upsert 마다 갱신
    # 최초 삽입 시각. upsert 의 set_ 에 포함하지 않으므로 갱신되지 않는다.
    # clock_timestamp(): 한 트랜잭션 안의 행끼리도 값이 달라 커서 기반 페이징에 안전.
    # 알림 중복 방지 기준 (rgst_dt 이후에 늦게 동기화된 공고도 놓치지 않기 위함).
    created_at = Column(
        DateTime(timezone=True), server_default=func.clock_timestamp(), nullable=False
    )


class BidBasisAmount(Base):
    """기초금액 정보 (공사/용역)"""
    __tablename__ = "bid_basis_amounts"

    bid_ntce_no = Column(String(50), primary_key=True)
    bid_ntce_ord = Column(String(10), primary_key=True, default="000")
    bid_type = Column(String(10), primary_key=True)  # 'cnstwk' or 'servc'
    data = Column(JSONB, nullable=False)
    fetched_at = Column(DateTime(timezone=True), server_default=func.now())


class BidPrtcptPsblRgn(Base):
    """참가가능지역 정보"""
    __tablename__ = "bid_prtcpt_psbl_rgns"

    bid_ntce_no = Column(String(50), primary_key=True)
    bid_ntce_ord = Column(String(10), primary_key=True)
    lmt_sno = Column(Integer, primary_key=True)
    prtcpt_psbl_rgn_nm = Column(String(200), index=True)
    rgst_dt = Column(String(30))
    bsns_div_nm = Column(String(50))
    fetched_at = Column(DateTime(timezone=True), server_default=func.now())


class BidIncntvRgn(Base):
    """가산지역 정보"""
    __tablename__ = "bid_incntv_rgns"
    __table_args__ = (
        PrimaryKeyConstraint("bid_ntce_no", "bid_ntce_ord", "sno"),
    )

    bid_ntce_no = Column(String(50), nullable=False)
    bid_ntce_ord = Column(String(10), nullable=False, default="000")
    sno = Column(Integer, nullable=False)
    incntv_rgn_nm = Column(String(200), index=True)
    ntce_ntice_dt = Column(String(30))
    fetched_at = Column(DateTime(timezone=True), server_default=func.now())


class BidJntcontrctDutyRgn(Base):
    """공동도급의무지역 정보"""
    __tablename__ = "bid_jntcontrct_duty_rgns"
    __table_args__ = (
        PrimaryKeyConstraint("bid_ntce_no", "bid_ntce_ord", "sno"),
    )

    bid_ntce_no = Column(String(50), nullable=False)
    bid_ntce_ord = Column(String(10), nullable=False, default="000")
    sno = Column(Integer, nullable=False)
    jntcontrct_duty_rgn_nm = Column(String(200), index=True)
    rgn_duty_jntcontrct_rt = Column(String(20))
    ntce_ntice_dt = Column(String(30))
    fetched_at = Column(DateTime(timezone=True), server_default=func.now())


class BidSubsiCnstty(Base):
    """부공종(부대공사 업종) 정보"""
    __tablename__ = "bid_subsi_cnsttys"
    __table_args__ = (
        PrimaryKeyConstraint("bid_ntce_no", "bid_ntce_ord", "sno"),
    )

    bid_ntce_no = Column(String(50), nullable=False)
    bid_ntce_ord = Column(String(10), nullable=False, default="000")
    sno = Column(Integer, nullable=False)
    subsi_cnstty_cd = Column(String(20))
    subsi_cnstty_nm = Column(String(300), index=True)
    subsi_cnstty_indstryty_evl_rt = Column(String(20))
    ntce_ntice_dt = Column(String(30))
    fetched_at = Column(DateTime(timezone=True), server_default=func.now())


class BidAttachment(Base):
    """첨부파일 목록 캐시 (공고별 온디맨드). data = list[BidAttachment] JSON"""
    __tablename__ = "bid_attachments"
    __table_args__ = (
        PrimaryKeyConstraint("bid_ntce_no", "bid_ntce_ord"),
    )

    bid_ntce_no = Column(String(50), nullable=False)
    bid_ntce_ord = Column(String(10), nullable=False, default="000")
    data = Column(JSONB, nullable=False)
    # 'api' (API 정상 응답) | 'legacy' (API 정상이나 빈 결과 -> 레거시 URL 폴백)
    # | 'failed' (API 오류 -> 레거시 폴백, 짧은 TTL 의 네거티브 캐시)
    kind = Column(String(10), nullable=False, default="api", server_default="api")
    fetched_at = Column(DateTime(timezone=True), server_default=func.now())


class UserLocation(Base):
    """사용자 소재지 정보"""
    __tablename__ = "user_locations"

    location_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), nullable=False, unique=True, index=True)
    location_name = Column(String(200), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class BidOpeningResult(Base):
    """개찰결과 데이터 캐시
    data=NULL  → 마지막 API 호출 실패 (에러 쿨다운 3분)
    data=[]    → API 성공 but 결과 없음 (빈 결과 쿨다운 10분)
    data=[...] → 유효한 결과 (캐시 반환)
    """
    __tablename__ = "bid_opening_results"
    __table_args__ = (
        PrimaryKeyConstraint("bid_ntce_no", "bid_ntce_ord"),
    )

    bid_ntce_no = Column(String(50), nullable=False)
    bid_ntce_ord = Column(String(10), nullable=False, default="000")
    data = Column(JSONB, nullable=True)
    fetched_at = Column(DateTime(timezone=True), server_default=func.now())


class BidLicenseLimit(Base):
    """면허제한 정보 - 허용업종 필터링용"""
    __tablename__ = "bid_license_limits"
    __table_args__ = (
        PrimaryKeyConstraint("bid_ntce_no", "bid_ntce_ord", "lmt_grp_no", "lmt_sno"),
    )

    bid_ntce_no = Column(String(50), nullable=False)
    bid_ntce_ord = Column(String(10), nullable=False, default="000")
    lmt_grp_no = Column(String(10), nullable=False)
    lmt_sno = Column(String(10), nullable=False)
    lcns_lmt_nm = Column(String(500), nullable=True)
    permsn_indstryty_list = Column(Text, nullable=True, index=True)
    bsns_div_nm = Column(String(30), nullable=True)
    rgst_dt = Column(String(30), nullable=True)
    indstryty_mfrc_fld_list = Column(Text, nullable=True)
    fetched_at = Column(DateTime(timezone=True), server_default=func.now())


class BidReservePrice(Base):
    """예정가격(plnprc) 정보 - 개찰 후에만 공개되는 정확한 사정율 산출용.

    사정율 = plnprc / bssamt
    bid_type='cnstwk' (공사) | 'servc' (용역)
    """
    __tablename__ = "bid_reserve_prices"
    __table_args__ = (
        PrimaryKeyConstraint("bid_ntce_no", "bid_ntce_ord", "bid_type"),
        Index("ix_bid_reserve_prices_fetched_at", "fetched_at"),
    )

    bid_ntce_no = Column(String(50), nullable=False)
    bid_ntce_ord = Column(String(10), nullable=False, default="000")
    bid_type = Column(String(10), nullable=False)
    bssamt = Column(BigInteger, nullable=True)
    plnprc = Column(BigInteger, nullable=True)
    bsis_plnprc = Column(BigInteger, nullable=True)
    rl_openg_dt = Column(String(20), nullable=True)
    data = Column(JSONB, nullable=True)
    fetched_at = Column(DateTime(timezone=True), server_default=func.now())


class BidStrategyBand(Base):
    """월 1회 재계산한 추천 사정율 밴드. 가장 최근 행이 현재 적용 밴드.

    밴드 값은 예비가격 범위 R(%) 대비 비율: 사정율 = 1 + ratio × R / 100.
    edge = 밴드 안에 고르게 투찰했을 때 기대 낙찰 ÷ 공정몫(1/참여자수).
    """
    __tablename__ = "bid_strategy_bands"

    id = Column(Integer, primary_key=True, autoincrement=True)
    computed_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    window_from = Column(String(12), nullable=False)   # 표본 개찰일시 시작 YYYYMMDDHHMM
    window_to = Column(String(12), nullable=False)
    sample_bids = Column(Integer, nullable=False)
    low_ratio = Column(Float, nullable=False)
    high_ratio = Column(Float, nullable=False)
    target_ratio = Column(Float, nullable=False)
    applied = Column(Boolean, nullable=False, server_default=sa_false())  # 이번 계산에서 밴드를 교체했는지
    active_edge = Column(Float, nullable=True)
    best_low_ratio = Column(Float, nullable=True)
    best_high_ratio = Column(Float, nullable=True)
    best_edge = Column(Float, nullable=True)
    center_edge = Column(Float, nullable=True)
    report = Column(JSONB, nullable=True)   # 참여자 수 구간별 성과, 예정가격 보강 통계


class DataSyncLog(Base):
    """데이터 동기화 로그 - 시간 윈도우 기반 동기화 추적

    sync_timestamp: 윈도우 시작 (YYYYMMDDHH00)
    window_end: 윈도우 끝 (YYYYMMDDHH59 또는 YYYYMMDD2359)
    - 시간별: 202602111300 ~ 202602111359
    - 일별 백필: 202602100000 ~ 202602102359

    window_end 가 PK 에 포함된다. 자정 시간별 윈도우(YYYYMMDD0000~0059)와
    일별 백필 윈도우(YYYYMMDD0000~2359)가 sync_timestamp 를 공유하므로,
    window_end 없이는 서로를 덮어써 일별 백필이 영구히 skip 된다.
    """
    __tablename__ = "data_sync_log"

    sync_timestamp = Column(String(12), primary_key=True)
    window_end = Column(String(12), primary_key=True)
    total_notices = Column(Integer, default=0)
    total_regions = Column(Integer, default=0)
    total_license_limits = Column(Integer, default=0)
    total_incntv_rgns = Column(Integer, default=0, server_default="0")
    total_jntcontrct_duty_rgns = Column(Integer, default=0, server_default="0")
    total_subsi_cnsttys = Column(Integer, default=0, server_default="0")
    # 가산지역/공동도급의무지역/부공종 3종이 모두 수집됐는지. 공고/지역/면허
    # 성공만으로 윈도우를 완료 마킹하고, 부속 데이터셋은 별도 재시도 단계가 처리.
    sub_datasets_synced = Column(
        Boolean, nullable=False, default=False, server_default=sa_false()
    )
    synced_at = Column(DateTime(timezone=True), server_default=func.now())


class BidNoticeDoc(Base):
    """입찰공고문 본문 스캔 결과 (신규공고 알림의 본문 키워드 규칙용).

    status: ok | no_doc | unsupported | failed (failed 는 attempts 상한까지 재시도)
    text_compact: 공백을 모두 제거한 본문 (키워드 부분일치 비교용)
    """
    __tablename__ = "bid_notice_docs"
    __table_args__ = (
        PrimaryKeyConstraint("bid_ntce_no", "bid_ntce_ord"),
    )

    bid_ntce_no = Column(String(50), nullable=False)
    bid_ntce_ord = Column(String(10), nullable=False, default="000")
    status = Column(String(20), nullable=False)
    text_compact = Column(Text, nullable=True)
    source_file_nm = Column(String(500), nullable=True)
    error = Column(String(200), nullable=True)
    attempts = Column(Integer, nullable=False, default=0, server_default="0")
    scanned_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
