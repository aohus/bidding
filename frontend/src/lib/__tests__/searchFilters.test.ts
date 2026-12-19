import { describe, it, expect } from 'vitest';
import { defaultSearchParams, toTagList } from '../searchFilters';

describe('toTagList', () => {
  it('배열은 문자열만 trim 해서 남긴다', () => {
    expect(toTagList([' 조경식재공사 ', '', 3, '나무병원'])).toEqual(['조경식재공사', '나무병원']);
  });

  it('쉼표 구분 문자열을 나눈다 (이전 저장 형식)', () => {
    expect(toTagList('조경식재ㆍ시설물공사업, 나무병원')).toEqual(['조경식재ㆍ시설물공사업', '나무병원']);
  });

  it('없거나 잘못된 값은 빈 배열', () => {
    expect(toTagList(undefined)).toEqual([]);
    expect(toTagList(null)).toEqual([]);
    expect(toTagList({ a: 1 })).toEqual([]);
  });

  it('첫 번째로 값이 있는 후보를 쓴다', () => {
    expect(toTagList(undefined, '조경')).toEqual(['조경']);
    expect(toTagList([], '조경')).toEqual(['조경']);
  });
});

describe('defaultSearchParams', () => {
  const today = new Date(2026, 11, 19, 15, 30);

  it('기본 조건이 없으면 오늘 개찰일 조건만', () => {
    expect(defaultSearchParams(null, today)).toEqual({
      inqryDiv: '2',
      inqryBgnDt: '202612190000',
      inqryEndDt: '202612192359',
      numOfRows: 100,
      pageNo: 1,
    });
  });

  it('저장한 보유 업종(주력 포함)·지역·현장을 날짜만 오늘로 바꿔 쓴다', () => {
    const params = defaultSearchParams(
      {
        inqryDiv: '1',
        startDate: '2025-01-01T00:00:00.000Z',
        regions: ['서울특별시', '경기도'],
        cnstrtsiteRgnNm: '서울',
        industries: ['조경식재ㆍ시설물공사업(조경식재공사)', '나무병원(1종)'],
        priceStart: '100',
        excludeClosed: 'Y',
        subsiCnsttys: ['철강구조물공사업'],
      },
      today,
    );

    expect(params).toMatchObject({
      inqryDiv: '1',
      inqryBgnDt: '202612190000',
      inqryEndDt: '202612192359',
      prtcptLmtRgnNm: '서울특별시,경기도',
      cnstrtsiteRgnNm: '서울',
      indstrytyNm: '조경식재ㆍ시설물공사업(조경식재공사),나무병원(1종)',
      presmptPrceBgn: '100',
      bidClseExcpYn: 'Y',
      subsiCnsttyNm: '철강구조물공사업',
    });
  });

  it('소재지 필터를 쓰면 참가제한지역은 보내지 않는다 (검색 버튼과 같은 규칙)', () => {
    const params = defaultSearchParams({ regions: ['서울특별시'], useLocationFilter: true }, today);
    expect(params.prtcptLmtRgnNm).toBeUndefined();
    expect(params.useLocationFilter).toBe(true);
  });
});
