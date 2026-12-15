import { describe, it, expect } from 'vitest';
import { toTagList } from '../searchFilters';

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
