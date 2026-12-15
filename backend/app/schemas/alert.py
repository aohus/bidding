"""알림 pull API 스키마 (개인 서버 연동용)."""
from datetime import datetime
from typing import Annotated, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

RULE_MAX_ITEMS = 20
RULE_MAX_ITEM_LENGTH = 50

RuleTerm = Annotated[str, StringConstraints(strip_whitespace=True, max_length=RULE_MAX_ITEM_LENGTH)]
RuleList = Annotated[list[RuleTerm], Field(default_factory=list, max_length=RULE_MAX_ITEMS)]


class AlertRules(BaseModel):
    """저장검색별 신규공고 알림 개인 규칙. 모든 매칭은 부분일치(대소문자 무시).

    - jntcontrctAllowedRgns: 지역의무공동도급 공고는 의무지역이 이 중 하나로 시작할 때만 통과
      (의무공동도급이 아닌 공고는 통과). 예: ["경기"]
    - mainCnstyInclude / industryInclude: 둘 중 하나라도 지정하면, 주공종명이 mainCnstyInclude 에
      맞거나 면허제한 업종이 industryInclude 에 맞는 공고만 통과. 예: ["조경식재공사", "나무병원"] / ["조경"]
    - mainCnstyExclude: 주공종명이 맞으면 제외 (포함 규칙보다 우선). 예: ["조경시설물"]
    - excludeDocKeywords: 입찰공고문 본문에 있으면 제외. 예: ["사전조사", "실태조사"]
    """
    model_config = ConfigDict(extra="forbid")

    jntcontrctAllowedRgns: RuleList
    mainCnstyInclude: RuleList
    mainCnstyExclude: RuleList
    industryInclude: RuleList
    excludeDocKeywords: RuleList

    @field_validator("*", mode="after")
    @classmethod
    def _drop_blank_and_dedupe(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(v for v in value if v))

    def is_empty(self) -> bool:
        return not any(self.model_dump().values())


class ApiKeyCreate(BaseModel):
    name: str = Field(..., max_length=50)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name must not be blank")
        return stripped


class ApiKeyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key_id: UUID
    name: str
    key_prefix: str
    created_at: Optional[datetime] = None
    last_used_at: Optional[datetime] = None


class ApiKeyCreated(ApiKeyResponse):
    """발급 직후 1회만 평문 키를 돌려준다."""
    key: str


class BidSummary(BaseModel):
    """알림 메시지 작성에 필요한 공고 요약."""
    bid_ntce_no: str
    bid_ntce_ord: str
    bid_ntce_nm: Optional[str] = None
    ntce_instt_nm: Optional[str] = None
    dminstt_nm: Optional[str] = None
    presmpt_prce: Optional[int] = None
    main_cnsty_nm: Optional[str] = None
    rgst_dt: Optional[str] = None  # YYYYMMDDHHMM (KST)
    bid_close_dt: Optional[str] = None
    openg_dt: Optional[str] = None
    detail_url: Optional[str] = None


class DeadlineAlert(BaseModel):
    d_day: int  # 0 = 오늘 마감, 1 = 내일 마감
    bookmark_id: UUID
    notes: Optional[str] = None
    bid: BidSummary


class DeadlineAlertsResponse(BaseModel):
    date: str  # 기준일 YYYYMMDD (KST)
    items: list[DeadlineAlert]


class OpeningResultAlert(BaseModel):
    bookmark_id: UUID
    result_at: datetime  # 개찰결과가 처음 확보된 시각
    my_bid_price: Optional[str] = None
    my_bid_rate: Optional[str] = None
    # 내 순위. 사업자번호 미등록/미참여면 None. 음수는 순위 미부여(유찰 등) 업체 중 추정 위치.
    my_rank: Optional[int] = None
    is_winner: bool = False
    total_bidders: Optional[int] = None
    winning_bid_price: Optional[str] = None
    winning_bid_rate: Optional[str] = None
    bid: BidSummary


class OpeningResultAlertsResponse(BaseModel):
    items: list[OpeningResultAlert]
    next_cursor: Optional[str] = None  # 다음 호출에 cursor 로 전달
    has_more: bool = False


class SavedSearchAlertUpdate(BaseModel):
    alert_enabled: Optional[bool] = None
    alert_rules: Optional[AlertRules] = None


class NewBidAlert(BaseModel):
    search_id: UUID
    search_name: str
    matched_at: datetime
    # None: 본문 규칙 없음 / "passed": 공고문 확인 후 통과 / "unverified": 공고문을 확인하지 못함
    doc_check: Optional[str] = None
    bid: BidSummary


class NewBidAlertsResponse(BaseModel):
    items: list[NewBidAlert]
    next_cursor: Optional[str] = None
    has_more: bool = False
