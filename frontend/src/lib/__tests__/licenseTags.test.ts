import { describe, it, expect } from 'vitest';
import {
  attachLegacyMfrc,
  catalogEntry,
  formatLicenseTag,
  parseLicenseTag,
  suggestLicenses,
} from '../licenseTags';
import type { LicenseCatalogEntry } from '@/types/bid';

const CATALOG: LicenseCatalogEntry[] = [
  { nm: '전기공사업', code: '0036', mfrcFlds: [], cnt: 900 },
  { nm: '조경식재ㆍ시설물공사업', code: '4993', mfrcFlds: ['조경시설물설치공사', '조경식재공사'], cnt: 500 },
  { nm: '지반조성ㆍ포장공사업', code: '4989', mfrcFlds: ['토공사', '포장공사'], cnt: 400 },
  { nm: '조경공사업', code: '0005', mfrcFlds: [], cnt: 100 },
  { nm: '나무병원(1종)', code: '4161', mfrcFlds: [], cnt: 50 },
  { nm: '해외건설업(전기공사업)', code: '9031', mfrcFlds: [], cnt: 5 },
];

describe('parseLicenseTag / formatLicenseTag', () => {
  it('주력 없는 태그', () => {
    expect(parseLicenseTag('전기공사업', CATALOG)).toEqual({ name: '전기공사업', mfrc: [] });
  });

  it('업종(주력1/주력2)', () => {
    expect(parseLicenseTag('조경식재ㆍ시설물공사업(조경식재공사/조경시설물설치공사)', CATALOG)).toEqual({
      name: '조경식재ㆍ시설물공사업',
      mfrc: ['조경식재공사', '조경시설물설치공사'],
    });
  });

  it('목록에 있는 괄호 업종명은 그대로 이름', () => {
    expect(parseLicenseTag('나무병원(1종)', CATALOG)).toEqual({ name: '나무병원(1종)', mfrc: [] });
  });

  it('주력이 아닌 괄호는 이름의 일부', () => {
    expect(parseLicenseTag('산림조합(지역조합)', CATALOG)).toEqual({ name: '산림조합(지역조합)', mfrc: [] });
  });

  it('format 은 parse 의 역', () => {
    expect(formatLicenseTag('조경식재ㆍ시설물공사업', ['조경식재공사'])).toBe('조경식재ㆍ시설물공사업(조경식재공사)');
    expect(formatLicenseTag('전기공사업', [])).toBe('전기공사업');
  });
});

describe('catalogEntry', () => {
  it('태그의 업종명으로 목록 항목을 찾는다', () => {
    expect(catalogEntry('조경식재ㆍ시설물공사업(조경식재공사)', CATALOG)?.code).toBe('4993');
    expect(catalogEntry('조경식재', CATALOG)).toBeUndefined();
  });
});

describe('suggestLicenses', () => {
  it('부분 입력으로 찾고, 앞부분 일치가 먼저, 다음은 많이 쓰인 순', () => {
    expect(suggestLicenses(CATALOG, '조경').map((e) => e.nm)).toEqual(['조경식재ㆍ시설물공사업', '조경공사업']);
    expect(suggestLicenses(CATALOG, '전기').map((e) => e.nm)).toEqual(['전기공사업', '해외건설업(전기공사업)']);
  });

  it('가운뎃점·공백을 무시한다', () => {
    expect(suggestLicenses(CATALOG, '조경식재 시설물').map((e) => e.nm)).toEqual(['조경식재ㆍ시설물공사업']);
  });

  it('이미 고른 업종은 빼고, 빈 입력이면 제안하지 않는다', () => {
    expect(suggestLicenses(CATALOG, '조경', ['조경공사업']).map((e) => e.nm)).toEqual(['조경식재ㆍ시설물공사업']);
    expect(suggestLicenses(CATALOG, '  ')).toEqual([]);
  });

  it('개수 제한', () => {
    expect(suggestLicenses(CATALOG, '공사', [], 2)).toHaveLength(2);
  });
});

describe('attachLegacyMfrc', () => {
  it('예전 주력분야 칸 값을 그 주력을 가진 업종 태그에 붙인다', () => {
    const result = attachLegacyMfrc(['나무병원(1종)', '조경식재ㆍ시설물공사업'], ['조경식재공사업'], CATALOG);

    expect(result).toEqual({ tags: ['나무병원(1종)', '조경식재ㆍ시설물공사업(조경식재공사)'], leftover: [] });
  });

  it('붙일 업종이 없으면 남긴다', () => {
    expect(attachLegacyMfrc(['전기공사업'], ['포장공사'], CATALOG)).toEqual({
      tags: ['전기공사업'],
      leftover: ['포장공사'],
    });
  });

  it('이미 괄호 주력이 있는 태그에는 합친다 (중복 없이)', () => {
    expect(attachLegacyMfrc(['지반조성ㆍ포장공사업(토공사)'], ['포장공사', '토공사'], CATALOG).tags).toEqual([
      '지반조성ㆍ포장공사업(토공사/포장공사)',
    ]);
  });
});
