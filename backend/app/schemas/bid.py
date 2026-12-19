from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class BidSearchParams(BaseModel):
    inqryDiv: str = "1"  # 1:공고게시일시, 2:개찰일시
    inqryBgnDt: str  # YYYYMMDDHHMM
    inqryEndDt: str  # YYYYMMDDHHMM
    prtcptLmtRgnNm: Optional[str] = None # 입찰참가제한지역명
    cnstrtsiteRgnNm: Optional[str] = None # 공사현장지역명
    indstrytyNm: Optional[str] = None # 보유 업종 쉼표구분 — 참가 가능한 공고만. '업종(주력)' 표기 가능
    indstrytyCd: Optional[str] = None # 업종코드
    presmptPrceBgn: Optional[str] = None # 추정가격범위시작
    presmptPrceEnd: Optional[str] = None  # 추정가격범위끝
    bidClseExcpYn: Optional[str] = None  # Y or N
    useLocationFilter: Optional[bool] = None  # 소재지 기준 참가가능지역 필터링
    orderBy: Optional[str] = None  # 정렬 컬럼 (rgstDt, bidClseDt, presmptPrce, bdgtAmt)
    orderDir: Optional[str] = None  # asc or desc
    incntvRgnOnly: Optional[bool] = None  # 가산지역 해당 공고만 (소재지 등록 시)
    # 공동도급의무지역: 의무지역이 없는 공고 + 의무지역에 내 소재지가 포함된 공고 (소재지 등록 시)
    jntcontrctDutyRgnOnly: Optional[bool] = None
    # 폐기: 업종 단어로 부공종을 매칭해 엉뚱한 공고가 섞였다. 무시한다 → subsiCnsttyNm 사용
    includeSubsiCnstty: Optional[bool] = None
    subsiCnsttyNm: Optional[str] = None  # 부공종(업종명) 쉼표구분 — 업종 AND 부공종
    mfrcFldNm: Optional[str] = None  # 면허 주력분야 쉼표구분 — 해당 주력분야이거나 주력분야 미지정
    numOfRows: int = 100
    pageNo: int = 1


class SubsiCnsttyInfo(BaseModel):
    nm: str
    evlRt: Optional[str] = None


class LicenseLimitInfo(BaseModel):
    nm: str  # 면허명 ('조경식재ㆍ시설물공사업')
    mfrcFlds: List[str] = []  # 해당 면허의 주력분야 (빈 목록 = 미지정)


class LicenseGroupInfo(BaseModel):
    """면허제한 그룹. 그룹끼리는 OR, 그룹 안 면허끼리는 AND."""
    grpNo: str
    lcnss: List[LicenseLimitInfo]


class LicenseCatalogEntry(BaseModel):
    """업종 목록 항목 — 면허제한/부공종 데이터에 실제로 나온 등록기준 업종명."""
    nm: str
    code: Optional[str] = None  # 업종코드 ('4993')
    mfrcFlds: List[str] = []  # 이 업종 공고에 쓰인 주력분야
    cnt: int = 0  # 등장 횟수 (많이 쓰인 순 정렬용)


class LicenseCatalogResponse(BaseModel):
    items: List[LicenseCatalogEntry]


class BidItem(BaseModel):
    bidNtceNo: str
    bidNtceOrd: str
    bidNtceNm: str
    ntceInsttNm: str
    dminsttNm: Optional[str] = None # 수요기관명
    bidMethdNm: Optional[str] = None # 입찰방법명
    mainCnsttyNm: Optional[str] = None # 주공종명
    cntrctCnclsMthdNm: Optional[str] = None # 계약체결방법명
    bidBeginDt: Optional[str] = None # 입찰시작일시
    bidClseDt: Optional[str] = None # 입찰마감일시
    opengDt: Optional[str] = None # 개찰일시
    bdgtAmt: Optional[str] = None # 예산금액
    asignBdgtAmt: Optional[str] = None # 배정예산금액
    presmptPrce: Optional[str] = None # 추정가격
    bidPrtcptLmtYn: Optional[str] = None # 입찰참가제한여부
    prearngPrceDcsnMthdNm: Optional[str] = None # 예정가격결정방법명
    dsgntCmptYn: Optional[str] = None # 지명경쟁여부
    arsltCmptYn: Optional[str] = None # 실적경쟁여부
    rgnDutyJntcontrctYn: Optional[str] = None # 지역의무공동도급여부 
    sucsfbidLwltRate: Optional[str] = None # 낙찰하한율
    sucsfbidMthdNm: Optional[str] = None # 낙찰방법명
    rgstDt: Optional[str] = None # 등록일시
    bidNtceUrl: Optional[str] = None # 입찰공고URL
    bidNtceDtlUrl: Optional[str] = None # 입찰공고상세URL
    ntceSpecDocUrl1: Optional[str] = None # 공고문서URL1
    ntceSpecDocUrl2: Optional[str] = None
    ntceSpecDocUrl3: Optional[str] = None
    ntceSpecDocUrl4: Optional[str] = None
    ntceSpecDocUrl5: Optional[str] = None
    ntceSpecFileNm1: Optional[str] = None
    ntceSpecFileNm2: Optional[str] = None
    ntceSpecFileNm3: Optional[str] = None
    ntceSpecFileNm4: Optional[str] = None
    ntceSpecFileNm5: Optional[str] = None
    sptDscrptDocUrl1: Optional[str] = None # 지원설명문서URL1
    sptDscrptDocUrl2: Optional[str] = None
    sptDscrptDocUrl3: Optional[str] = None
    sptDscrptFileNm1: Optional[str] = None
    sptDscrptFileNm2: Optional[str] = None
    sptDscrptFileNm3: Optional[str] = None
    stdNtceDocUrl: Optional[str] = None # 표준공고문서URL
    stdNtceDocFileNm: Optional[str] = None # 표준공고문서파일명
    cnstrtsiteRgnNm: Optional[str] = None
    cmmnSpldmdCorpYn: Optional[str] = None
    indstrytyLmtYn: Optional[str] = None
    indstrytyMfrcFldEvlYn: Optional[str] = None # 업종 주력분야 평가 대상 여부
    rgnLmtBidLocplcJdgmBssCd: Optional[str] = None # 지역제한입찰소재지판단기준코드
    rgnLmtBidLocplcJdgmBssNm: Optional[str] = None # 지역제한입찰소재지판단기준명
    # 참고자료 v1.2 (2026.04.10) 신규 항목
    sucsfbidMthdAppStd: Optional[str] = None # 낙찰방법적용기준
    befBidBbancNo: Optional[str] = None # 이전입찰공고번호
    prtcptPsblRgnNms: Optional[str] = None # 참가가능지역명 (검색결과용, 쉼표구분)
    permsnIndstrytyListNms: Optional[str] = None # 허용업종목록 (검색결과용, 쉼표구분)
    indstrytyMfrcFldListNms: Optional[str] = None # 주력분야목록 (검색결과용, 쉼표구분)
    lcnsLmtGrps: Optional[List[LicenseGroupInfo]] = None # 면허제한 그룹 구조 (허용업종 표시용)
    # 02 API 전환: 읽기 시점에 계산되는 부속 데이터
    incntvRgnNms: Optional[str] = None # 가산지역명 (쉼표구분)
    jntcontrctDutyRgnNms: Optional[str] = None # 공동도급의무지역명 (쉼표구분)
    rgnDutyJntcontrctRt: Optional[str] = None # 지역의무공동도급비율(%)
    subsiCnsttys: Optional[List["SubsiCnsttyInfo"]] = None # 부공종 목록
    isIncntvRgnMatch: Optional[bool] = None # None = 사용자 소재지 미등록
    isJntcontrctDutyRgnMatch: Optional[bool] = None


class BidApiResponse(BaseModel):
    items: List[BidItem]
    totalCount: int
    numOfRows: int
    pageNo: int
    sync_in_progress: bool = False


class BidAValueItem(BaseModel):
    bidNtceNo: str        # 입찰공고번호
    bidNtceOrd: Optional[str] = None # 입찰공고차수
    bidNtceNm: Optional[str] = None # 입찰공고명
    bssamt: Optional[str] = None # 기초금액
    basePrceAamt: Optional[str] = None     # 기초금액 A값 (Deprecated or keep for compatibility if needed, but spec emphasizes bssamt)
    sftyMngcst: Optional[str] = None       # 산업안전보건관리비
    sftyChckMngcst: Optional[str] = None   # 안전관리비
    rtrfundNon: Optional[str] = None       # 퇴직공제부금비
    mrfnHealthInsrprm: Optional[str] = None # 국민건강보험료
    npnInsrprm: Optional[str] = None       # 국민연금보험료
    odsnLngtrmrcprInsrprm: Optional[str] = None # 노인장기요양보험료
    qltyMngcst: Optional[str] = None      # 품질관리비
    qltyMngcstAObjYn: Optional[str] = None # 품질관리비A적용대상여부
    envCnsrvcst: Optional[str] = None      # 환경보전비
    lbrcstBssRate: Optional[str] = None    # 노무비기준율
    rmrk1: Optional[str] = None            # 비고1
    rmrk2: Optional[str] = None            # 비고2
    inptDt: Optional[str] = None           # 입력일시
    rsrvtnPrceRngBgnRate: Optional[str] = None # 예비가격범위시작률
    rsrvtnPrceRngEndRate: Optional[str] = None # 예비가격범위종료율
    etcGnrlexpnsBssRate: Optional[str] = None # 기타경비기준율
    usefulAmt: Optional[str] = None        # 가용금액
    resultCode: Optional[str] = None       # 결과코드
    bssamtOpenDt: Optional[str] = None     # 기초금액공개일시
    evlBssAmt: Optional[str] = None        # 평가기준금액
    gnrlMngcstBssRate: Optional[str] = None # 일반관리비기준율
    scontrctPayprcePayGrntyFee: Optional[str] = None # 하도급대금지급보증수수료
    dfcltydgrCfcnt: Optional[str] = None   # 난이도계수
    prftBssRate: Optional[str] = None      # 이윤기준율
    bidClsfcNo: Optional[str] = None       # 입찰분류번호
    bidPrceCalclAValYn: Optional[str] = None # 입찰가격산식A여부
    bssAmtPurcnstcst: Optional[str] = None # 기초금액순공사비
    smkpAmt: Optional[str] = None          # 표준시장단가금액 (원화,원)
    smkpAmtYn: Optional[str] = None        # 표준시장단가금액A적용대상여부


class PrtcptPsblRgnItem(BaseModel):
    bidNtceNo: str
    bidNtceOrd: Optional[str] = None
    lmtSno: Optional[int] = None
    prtcptPsblRgnNm: Optional[str] = None
    rgstDt: Optional[str] = None
    bsnsDivNm: Optional[str] = None


class BidAttachmentItem(BaseModel):
    """공고 첨부파일 (getBidPblancListInfoAtchFileInfo02)."""
    bidNtceNo: str
    bidNtceOrd: str
    atchSno: Optional[str] = None
    atchDocDivNm: Optional[str] = None
    atchFileNm: Optional[str] = None
    atchFileUrl: Optional[str] = None


class BidEorderAttachmentItem(BaseModel):
    """전자발주 첨부파일 (getBidPblancListInfoEorderAtchFileInfo02)."""
    bidNtceNo: str
    bidNtceOrd: Optional[str] = None
    atchSno: Optional[str] = None
    eorderDocDivNm: Optional[str] = None
    eorderAtchFileNm: Optional[str] = None
    eorderAtchFileUrl: Optional[str] = None


class IncntvRgnItem(BaseModel):
    """가산지역 (응답 키가 대문자 I 로 시작)."""
    model_config = ConfigDict(populate_by_name=True)

    bidNtceNo: str
    bidNtceOrd: str
    ntceNticeDt: Optional[str] = None
    sno: Optional[str] = None
    incntvRgnNm: Optional[str] = Field(default=None, alias="IncntvRgnNm")


class JntcontrctDutyRgnItem(BaseModel):
    """공동도급의무지역 (응답 키가 대문자 J 로 시작)."""
    model_config = ConfigDict(populate_by_name=True)

    bidNtceNo: str
    bidNtceOrd: str
    ntceNticeDt: Optional[str] = None
    sno: Optional[str] = None
    rgnDutyJntcontrctRt: Optional[str] = None
    jntcontrctDutyRgnNm: Optional[str] = Field(
        default=None, alias="JntcontrctDutyRgnNm"
    )


class SubsiCnsttyItem(BaseModel):
    """부공종 (getBidPblancSubsiCnsttyIndstrytyListInfo02)."""
    bidNtceNo: str
    bidNtceOrd: str
    ntceNticeDt: Optional[str] = None
    sno: Optional[str] = None
    subsiCnsttyCd: Optional[str] = None
    subsiCnsttyNm: Optional[str] = None
    subsiCnsttyIndstrytyEvlRt: Optional[str] = None


class BidAttachment(BaseModel):
    """API 응답용 통합 첨부파일."""
    source: Literal["ntce", "eorder", "legacy"]
    docDivNm: Optional[str] = None
    fileNm: str
    fileUrl: str
    sno: Optional[int] = None


class BidAttachmentsResponse(BaseModel):
    bidNtceNo: str
    bidNtceOrd: str
    items: List[BidAttachment]


class LicenseLimitItem(BaseModel):
    bidNtceNo: str
    bidNtceOrd: Optional[str] = None
    lmtGrpNo: Optional[str] = None
    lmtSno: Optional[str] = None
    lcnsLmtNm: Optional[str] = None
    permsnIndstrytyList: Optional[str] = None
    bsnsDivNm: Optional[str] = None
    rgstDt: Optional[str] = None
    indstrytyMfrcFldList: Optional[str] = None


class UserLocationCreate(BaseModel):
    location_name: str


class UserLocationResponse(BaseModel):
    location_id: str
    user_id: str
    location_name: str


class DataSyncResponse(BaseModel):
    synced: bool
    total_notices: int
    total_regions: int
    message: str


class BidResultItem(BaseModel):
    opengRank: Optional[str] = None
    prcbdrBizno: Optional[str] = None
    prcbdrNm: Optional[str] = None
    prcbdrCeoNm: Optional[str] = None
    bidprcAmt: Optional[str] = None
    bidprcrt: Optional[str] = None
    rmrk: Optional[str] = None
    bidprcDt: Optional[str] = None
    bidNtceNo: Optional[str] = None
    bidNtceOrd: Optional[str] = None
    opengRsltDivNm: Optional[str] = None


class BidResultResponse(BaseModel):
    bid_ntce_no: str
    results: List[BidResultItem]
    user_rank: Optional[BidResultItem] = None
    total_bidders: int
