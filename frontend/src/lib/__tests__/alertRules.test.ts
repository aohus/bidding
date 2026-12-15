import { describe, it, expect } from 'vitest';
import {
  ALERT_RULE_FIELDS,
  EMPTY_ALERT_RULES,
  countActiveRules,
  normalizeAlertRules,
} from '../alertRules';

describe('normalizeAlertRules', () => {
  it('빈 값/누락 키는 빈 배열로 채운다', () => {
    expect(normalizeAlertRules(undefined)).toEqual(EMPTY_ALERT_RULES);
    expect(normalizeAlertRules({})).toEqual(EMPTY_ALERT_RULES);
  });

  it('문자열만 남기고 trim·중복 제거한다', () => {
    const rules = normalizeAlertRules({
      excludeDocKeywords: [' 사전조사 ', '', '실태조사', '사전조사', 3],
      industryInclude: '조경',
    } as never);
    expect(rules.excludeDocKeywords).toEqual(['사전조사', '실태조사']);
    expect(rules.industryInclude).toEqual([]);
  });

  it('알 수 없는 키는 버린다', () => {
    const rules = normalizeAlertRules({ bogus: ['x'], mainCnstyExclude: ['조경시설물'] } as never);
    expect(Object.keys(rules).sort()).toEqual(Object.keys(EMPTY_ALERT_RULES).sort());
    expect(rules.mainCnstyExclude).toEqual(['조경시설물']);
  });
});

describe('countActiveRules', () => {
  it('값이 있는 규칙 개수', () => {
    expect(countActiveRules(EMPTY_ALERT_RULES)).toBe(0);
    expect(countActiveRules({ ...EMPTY_ALERT_RULES, industryInclude: ['조경'], excludeDocKeywords: ['a'] })).toBe(2);
  });
});

describe('ALERT_RULE_FIELDS', () => {
  it('모든 규칙 키에 대한 입력 설명이 있다', () => {
    expect(ALERT_RULE_FIELDS.map((f) => f.key).sort()).toEqual(Object.keys(EMPTY_ALERT_RULES).sort());
  });
});
