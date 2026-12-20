// API Response
export interface BidApiResponse {
  response: {
    header: {
      resultCode: string;
      resultMsg: string;
    };
    body: {
      items?: BidItem[];
      numOfRows: number;
      pageNo: number;
      totalCount: number;
    };
  };
}

export interface BidSearchParams {
  inqryDiv: '1' | '2'; // 1:공고게시일시, 2:개찰일시
  inqryBgnDt: string; // YYYYMMDDHHMM
  inqryEndDt: string; // YYYYMMDDHHMM
  prtcptLmtRgnNm?: string; // 참가제한지역명
  cnstrtsiteRgnNm?: string; // 공사현장지역명
  indstrytyNm?: string; // 보유 업종 (쉼표구분) — 참가 가능한 공고만. '업종(주력)' 표기 가능
  presmptPrceBgn?: string; // 추정가격시작
  presmptPrceEnd?: string; // 추정가격종료
  bidClseExcpYn?: 'Y' | 'N'; // 입찰마감제외여부
  useLocationFilter?: boolean; // 소재지 기준 참가가능지역 필터링
  incntvRgnOnly?: boolean; // 가산지역에 사용자 소재지가 포함된 공고만 (소재지 등록 필요)
  jntcontrctDutyRgnOnly?: boolean; // 공동도급의무지역에 사용자 소재지가 포함된 공고만 (소재지 등록 필요)
  mfrcFldNm?: string; // 면허 주력분야 (쉼표구분) — 해당 주력분야이거나 지정 없는 공고
  subsiCnsttyNm?: string; // 부공종 업종명 (쉼표구분) — 업종 AND 부공종
  orderBy?: string; // 정렬 컬럼
  orderDir?: 'asc' | 'desc'; // 정렬 방향
  numOfRows?: number;
  pageNo?: number;
  ServiceKey?: string; // Optional now, managed by backend
}

export interface BidItem {
  bidNtceNo: string; // 입찰공고번호
  bidNtceOrd: string; // 입찰공고차수
  bidNtceNm: string; // 입찰공고명
  ntceInsttNm: string; // 공고기관명
  dminsttNm: string; // 수요기관명
  bidMethdNm: string; // 입찰방식명
  cntrctCnclsMthdNm: string; // 계약체결방법명
  bidBeginDt: string; // 입찰개시일시
  bidClseDt: string; // 입찰마감일시
  opengDt: string; // 개찰일시
  bdgtAmt: string; // 예산금액
  asignBdgtAmt?: string; // 배정예산금액
  presmptPrce: string; // 추정가격
  prearngPrceDcsnMthdNm: string; // 예정가격결정방법명
  sucsfbidLwltRate: string; // 낙찰하한율
  sucsfbidMthdNm: string; // 낙찰방법명
  rgstDt: string; // 등록일시
  ntceSpecDocUrl1?: string;
  ntceSpecDocUrl2?: string;
  ntceSpecDocUrl3?: string;
  ntceSpecDocUrl4?: string;
  ntceSpecDocUrl5?: string;
  ntceSpecFileNm1?: string;
  ntceSpecFileNm2?: string;
  ntceSpecFileNm3?: string;
  ntceSpecFileNm4?: string;
  ntceSpecFileNm5?: string;
  sptDscrptDocUrl1?: string;
  sptDscrptDocUrl2?: string;
  sptDscrptDocUrl3?: string;
  sptDscrptFileNm1?: string;
  sptDscrptFileNm2?: string;
  sptDscrptFileNm3?: string;
  stdNtceDocUrl?: string;
  stdNtceDocFileNm?: string;
  bidNtceUrl?: string;
  bidNtceDtlUrl?: string;
  cnstrtsiteRgnNm?: string; // 공사현장지역명
  cmmnSpldmdCorpYn?: string; // 공동수급방식명
  mainCnsttyNm?: string; // 주공종명
  indstrytyLmtYn?: string; // 업종제한여부
  indstrytyMfrcFldEvlYn?:string;  // 업종 주력분야 평가 대상 여부
  rgnLmtBidLocplcJdgmBssCd?: string; // 지역제한입찰소재지판단기준코드
  rgnLmtBidLocplcJdgmBssNm?: string; // 지역제한입찰소재지판단기준명
  prtcptPsblRgnNms?: string; // 참가가능지역명 (쉼표구분)
  permsnIndstrytyListNms?: string; // 허용업종목록 (쉼표구분)
  indstrytyMfrcFldListNms?: string; // 주력분야목록 (쉼표구분)
  lcnsLmtGrps?: LicenseGroupInfo[] | null; // 면허제한 그룹 (그룹끼리 OR, 그룹 안 AND)
  incntvRgnNms?: string | null; // 가산지역명 (쉼표구분)
  jntcontrctDutyRgnNms?: string | null; // 공동도급의무지역명 (쉼표구분)
  rgnDutyJntcontrctRt?: string | null; // 지역의무공동도급비율 (%)
  subsiCnsttys?: SubsiCnsttyInfo[] | null; // 부공종 목록
  isIncntvRgnMatch?: boolean | null; // 사용자 소재지가 가산지역에 포함 (null = 소재지 미등록)
  isJntcontrctDutyRgnMatch?: boolean | null; // 사용자 소재지가 공동도급의무지역에 포함
}

export interface LicenseCatalogEntry {
  nm: string; // 실제 등록기준 업종명
  code?: string | null; // 업종코드
  mfrcFlds: string[]; // 이 업종 공고에 쓰인 주력분야
  cnt: number; // 등장 횟수
}

export interface LicenseLimitInfo {
  nm: string; // 면허명
  mfrcFlds: string[]; // 주력분야 (빈 배열 = 미지정)
}

export interface LicenseGroupInfo {
  grpNo: string;
  lcnss: LicenseLimitInfo[];
}

export interface SubsiCnsttyInfo {
  nm: string; // 부공종명
  evlRt?: string | null; // 업종평가비율 (%)
}

export type BidAttachmentSource = 'ntce' | 'eorder' | 'legacy';

export interface BidAttachment {
  source: BidAttachmentSource; // ntce: 공고 첨부, eorder: e발주 첨부, legacy: 공고 원문 URL 필드
  docDivNm: string | null; // 문서구분명 (공고서, 내역서 등)
  fileNm: string;
  fileUrl: string;
  sno: number | null;
}

export interface BidAttachmentsResponse {
  bidNtceNo: string;
  bidNtceOrd: string;
  items: BidAttachment[];
}


export type ReserveRateSource = 'group_avg' | 'group_median' | 'fallback_default';
export type TargetRateSource = 'strategy_band' | 'manual';

export interface EstimateRateResponse {
  expected_reserve_rate: number;
  source: ReserveRateSource;
  sample_size: number;
  matched_keys: string[];
  p25?: number | null;
  p75?: number | null;
}

/** 월 1회 재계산되는 추천 사정율 밴드 (예비가격 범위 R 대비 비율) */
export interface StrategyBandResponse {
  low_ratio: number;
  high_ratio: number;
  target_ratio: number;
  source: 'computed' | 'default';
  computed_at?: string | null;
  sample_bids?: number | null;
  current_edge?: number | null; // 현재 밴드의 낙찰확률 (공정몫 1/N 대비 배수)
  center_edge?: number | null;  // 사정율 100% 부근 투찰의 낙찰확률 (비교용)
}

export interface EstimateRateDistributionItem {
  bid_ntce_no: string;
  bid_ntce_nm?: string | null;
  openg_dt?: string | null;
  bssamt?: number | null;
  plnprc?: number | null;
  reserve_rate: number;
}

export interface EstimateRateDistributionResponse {
  matched_keys: string[];
  sample_size: number;
  avg_rate?: number | null;
  median_rate?: number | null;
  p25?: number | null;
  p75?: number | null;
  items: EstimateRateDistributionItem[];
}

export type BidCalculationResult =
  | {
      ok: true;
      optimalBidPrice: number;        // 추천 투찰금액 (원)
      estimatedLowerBound: number;    // 추정 낙찰하한가 (원)
      recommendedRange: { low: number; high: number }; // 추천 투찰 구간 (밴드 양끝 사정율의 낙찰하한가)
      reserveRateBand: { low: number; high: number };  // 추천 사정율 밴드 (예: 0.9825 ~ 0.9925)
      reserveRangePercent: number;    // 예비가격 범위 R (±R%)
      reserveRangeAssumed: boolean;   // 공고에 범위 정보가 없어 ±3% 로 가정했는지
      basisAmount: number;            // 기초금액 (또는 배정예산금액 fallback)
      usedFallback: boolean;          // 배정예산금액을 기초금액 대신 사용했는지
      aValue: number;                 // A값
      lowerLimitRate: number;         // 낙찰하한율 (%)
      expectedPresumedPrice: number;  // 추정 예정가격 (= basisAmount × expectedReserveRate)
      expectedReserveRate: number;    // 목표 사정율 (기본: 경쟁 밀집 회피 밴드의 목표)
      bidRate: number;                // 투찰률 (%) = 추천 투찰금액 ÷ 추정 예정가격 (나라장터 개찰결과와 같은 정의)
      basisBidRate: number;           // 기초금액 대비 투찰률 (%) = 추천 투찰금액 ÷ 기초금액 (참고용)
      targetRateSource: TargetRateSource; // 목표 사정율 출처
      margin: string;                 // "없음" | "+1,000원" 등 (동적)
      note: string;                   // 전략 설명 (동적)
    }
  | {
      ok: false;
      error: string;
    };

export interface BidAValueItem {
  bidNtceNo: string;        // 입찰공고번호
  bidNtceOrd?: string;      // 입찰공고차수
  bidNtceNm?: string;       // 입찰공고명
  bssamt?: string;          // 기초금액
  basePrceAamt?: string;    // 기초금액 A값
  sftyMngcst?: string;      // 산업안전보건관리비
  sftyChckMngcst?: string;  // 안전관리비
  rtrfundNon?: string;      // 퇴직공제부금비
  mrfnHealthInsrprm?: string; // 국민건강보험료
  npnInsrprm?: string;      // 국민연금보험료
  odsnLngtrmrcprInsrprm?: string; // 노인장기요양보험료
  qltyMngcst?: string;     // 품질관리비
  qltyMngcstAObjYn?: string; // 품질관리비A적용대상여부
  envCnsrvcst?: string;     // 환경보전비
  lbrcstBssRate?: string;   // 노무비기준율
  rmrk1?: string;           // 비고1
  rmrk2?: string;           // 비고2
  inptDt?: string;          // 입력일시
  rsrvtnPrceRngBgnRate?: string; // 예비가격범위시작률
  rsrvtnPrceRngEndRate?: string; // 예비가격범위종료율
  etcGnrlexpnsBssRate?: string; // 기타경비기준율
  usefulAmt?: string;       // 가용금액
  resultCode?: string;      // 결과코드
  bssamtOpenDt?: string;    // 기초금액공개일시
  evlBssAmt?: string;       // 평가기준금액
  gnrlMngcstBssRate?: string; // 일반관리비기준율
  scontrctPayprcePayGrntyFee?: string; // 하도급대금지급보증수수료
  dfcltydgrCfcnt?: string;  // 난이도계수
  prftBssRate?: string;     // 이윤기준율
  bidClsfcNo?: string;      // 입찰분류번호
  bidPrceCalclAValYn?: string; // 입찰가격산식A여부
  bssAmtPurcnstcst?: string; // 기초금액순공사비
  smkpAmt?: string;         // 표준시장단가금액 (원화,원)
  smkpAmtYn?: string;       // 표준시장단가금액A적용대상여부
}

export interface PrtcptPsblRgnItem {
  bidNtceNo: string;
  bidNtceOrd?: string;
  lmtSno?: number;
  prtcptPsblRgnNm?: string;
  rgstDt?: string;
  bsnsDivNm?: string;
}

export interface UserLocation {
  location_id: string;
  user_id: string;
  location_name: string;
}

export interface BookmarkWithStatus {
  bookmark_id: string;
  user_id: string;
  bid_notice_no: string;
  bid_notice_name: string;
  bid_notice_ord?: string;
  status: 'interested' | 'bid_completed';
  bid_price?: number;
  notes?: string;
  created_at: string;
  updated_at?: string;
  bid_close_dt?: string;
  openg_dt?: string;
  openg_completed?: boolean;
  actual_bid_price?: string;
  bid_rate?: string;
  rank?: string;
  total_bidders?: number;
  winning_bid_price?: string;
  winning_bid_rate?: string;
}

export interface BidResultItem {
  opengRank?: string;
  prcbdrBizno?: string;
  prcbdrNm?: string;
  prcbdrCeoNm?: string;
  bidprcAmt?: string;
  bidprcrt?: string;
  rmrk?: string;
  bidprcDt?: string;
  opengRsltDivNm?: string;
}

export interface BidResultResponse {
  bid_ntce_no: string;
  results: BidResultItem[];
  user_rank?: BidResultItem;
  total_bidders: number;
}

export type BookmarkSortField = 'openg_dt' | 'bid_close_dt' | 'created_at' | 'rank';
export type BookmarkSortDir = 'asc' | 'desc';
export type BookmarkOpengStatus = 'all' | 'today' | 'upcoming' | 'waiting' | 'completed';

export interface BookmarkListMeta {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  counts: Record<string, number>;
}

export interface PaginatedBookmarks {
  items: BookmarkWithStatus[];
  meta: BookmarkListMeta;
}

export interface BusinessProfile {
  business_number: string | null;
  company_name: string | null;
  representative_name: string | null;
}

