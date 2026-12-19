import type { BidSearchParams } from '@/types/bid';

/** 저장된 검색 조건 값(배열 또는 쉼표 구분 문자열)을 태그 목록으로 바꾼다. 앞선 후보 우선. */
export function toTagList(...candidates: unknown[]): string[] {
  for (const value of candidates) {
    const items = Array.isArray(value)
      ? value.filter((v): v is string => typeof v === 'string')
      : typeof value === 'string'
        ? value.split(',')
        : [];
    const tags = items.map((v) => v.trim()).filter(Boolean);
    if (tags.length > 0) return tags;
  }
  return [];
}

const DEFAULT_ROWS = 100;

const yyyymmdd = (d: Date): string =>
  `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}`;

const optionalText = (value: unknown): string | undefined =>
  typeof value === 'string' && value.trim() ? value.trim() : undefined;

const joinTags = (...candidates: unknown[]): string | undefined => toTagList(...candidates).join(',') || undefined;

/**
 * 기본 검색 조건(기본값 저장)으로 오늘 날짜 검색 파라미터를 만든다.
 * 키 이름은 SearchForm.getCurrentFilters 가 저장하는 것과 같다. 조회 기간만 오늘로 바꾼다.
 */
export function defaultSearchParams(saved: Record<string, unknown> | null | undefined, today: Date): BidSearchParams {
  const day = yyyymmdd(today);
  const base: BidSearchParams = {
    inqryDiv: '2',
    inqryBgnDt: `${day}0000`,
    inqryEndDt: `${day}2359`,
    numOfRows: DEFAULT_ROWS,
    pageNo: 1,
  };
  if (!saved) return base;

  const useLocationFilter = saved.useLocationFilter === true;
  const excludeClosed = saved.excludeClosed;
  return {
    ...base,
    inqryDiv: saved.inqryDiv === '1' || saved.inqryDiv === '2' ? saved.inqryDiv : base.inqryDiv,
    // 검색 버튼과 같은 규칙: 소재지 필터를 쓰면 참가제한지역은 보내지 않는다
    prtcptLmtRgnNm: useLocationFilter ? undefined : joinTags(saved.regions),
    cnstrtsiteRgnNm: optionalText(saved.cnstrtsiteRgnNm),
    indstrytyNm: joinTags(saved.industries),
    presmptPrceBgn: optionalText(saved.priceStart),
    presmptPrceEnd: optionalText(saved.priceEnd),
    bidClseExcpYn: excludeClosed === 'Y' || excludeClosed === 'N' ? excludeClosed : undefined,
    useLocationFilter: useLocationFilter || undefined,
    incntvRgnOnly: saved.incntvRgnOnly === true || undefined,
    jntcontrctDutyRgnOnly: saved.jntcontrctDutyRgnOnly === true || undefined,
    mfrcFldNm: joinTags(saved.mfrcFlds, saved.mfrcFldNm),
    subsiCnsttyNm: joinTags(saved.subsiCnsttys, saved.subsiCnsttyNm),
  };
}
