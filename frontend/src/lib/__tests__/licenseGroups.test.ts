import { describe, it, expect } from 'vitest';
import { groupLabel, formatLicenseGroup, formatLicenseGroups } from '../licenseGroups';
import type { LicenseGroupInfo } from '@/types/bid';

const R26BK01910775: LicenseGroupInfo[] = [
  { grpNo: '1', lcnss: [{ nm: '조경공사업', mfrcFlds: [] }] },
  {
    grpNo: '2',
    lcnss: [
      { nm: '조경식재ㆍ시설물공사업', mfrcFlds: ['조경식재공사'] },
      { nm: '상ㆍ하수도설비공사업', mfrcFlds: [] },
    ],
  },
];

describe('groupLabel', () => {
  it('그룹 순서를 원문자로 표시한다', () => {
    expect(groupLabel(0)).toBe('①');
    expect(groupLabel(19)).toBe('⑳');
  });

  it('20개를 넘으면 괄호 숫자', () => {
    expect(groupLabel(20)).toBe('(21)');
  });
});

describe('formatLicenseGroup', () => {
  it('그룹 안 면허는 + 로 잇고 주력분야는 괄호로 붙인다', () => {
    expect(formatLicenseGroup(R26BK01910775[1])).toBe(
      '조경식재ㆍ시설물공사업(주력 조경식재공사) + 상ㆍ하수도설비공사업',
    );
  });
});

describe('formatLicenseGroups', () => {
  it('그룹이 여러 개면 번호를 붙이고 "또는" 으로 구분한다', () => {
    expect(formatLicenseGroups(R26BK01910775)).toBe(
      '① 조경공사업 또는 ② 조경식재ㆍ시설물공사업(주력 조경식재공사) + 상ㆍ하수도설비공사업',
    );
  });

  it('그룹이 하나면 번호 없이', () => {
    expect(formatLicenseGroups([R26BK01910775[0]])).toBe('조경공사업');
  });

  it('없으면 빈 문자열', () => {
    expect(formatLicenseGroups([])).toBe('');
    expect(formatLicenseGroups(undefined)).toBe('');
  });
});
