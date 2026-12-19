import { describe, it, expect } from 'vitest';
import {
  forgetStoredSearchParams,
  persistSearchParams,
  readStoredSearchParams,
  SEARCH_PARAMS_KEY,
} from '../useSearchState';

const fakeStorage = (init: Record<string, string> = {}) => {
  const data = new Map(Object.entries(init));
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
  };
};

describe('저장된 마지막 검색 조건', () => {
  it('저장된 값을 읽는다', () => {
    const storage = fakeStorage({ [SEARCH_PARAMS_KEY]: JSON.stringify({ indstrytyNm: '조경공사업' }) });
    expect(readStoredSearchParams(storage)).toEqual({ indstrytyNm: '조경공사업' });
  });

  it('없거나 깨진 값은 null', () => {
    expect(readStoredSearchParams(fakeStorage())).toBeNull();
    expect(readStoredSearchParams(fakeStorage({ [SEARCH_PARAMS_KEY]: '{' }))).toBeNull();
  });

  it('기본값 저장 뒤 재진입하면 예전 검색 조건이 폼을 덮어쓰지 않는다 (회귀)', () => {
    // 예전 업종으로 검색 → 새 업종을 기본값으로 저장 → 재진입
    const storage = fakeStorage({ [SEARCH_PARAMS_KEY]: JSON.stringify({ indstrytyNm: '조경공사업' }) });

    forgetStoredSearchParams(storage);

    expect(readStoredSearchParams(storage)).toBeNull();
  });

  it('기본값 저장 뒤 같은 검색의 페이지·정렬만 바꾸면 예전 조건을 다시 저장하지 않는다 (회귀)', () => {
    const oldSearch = { inqryDiv: '1' as const, inqryBgnDt: '202612010000', inqryEndDt: '202612012359', indstrytyNm: '조경공사업' };
    const storage = fakeStorage({ [SEARCH_PARAMS_KEY]: JSON.stringify(oldSearch) });
    forgetStoredSearchParams(storage);

    persistSearchParams(storage, oldSearch, oldSearch); // 페이지 이동: 같은 조건 객체로 다시 검색

    expect(readStoredSearchParams(storage)).toBeNull();
  });

  it('폼에서 새로 검색하면 그 조건을 저장하고, null 이면 지운다', () => {
    const storage = fakeStorage();
    const next = { inqryDiv: '2' as const, inqryBgnDt: '202612190000', inqryEndDt: '202612192359', indstrytyNm: '나무병원(1종)' };

    persistSearchParams(storage, null, next);
    expect(readStoredSearchParams(storage)).toEqual(next);

    persistSearchParams(storage, next, null);
    expect(readStoredSearchParams(storage)).toBeNull();
  });
});
