import { describe, it, expect } from 'vitest';
import {
  DEFAULT_STRATEGY_BAND,
  describeBandBasis,
  isNonStandardSucsfbidMethod,
  isReserveRangeKnown,
  reserveRangePercent,
  targetReserveRates,
  toStrategyBand,
} from '../bidStrategy';

describe('reserveRangePercent', () => {
  it('예비가격범위 시작/종료율의 절댓값 중 큰 값을 쓴다 (±3%)', () => {
    expect(reserveRangePercent({ rsrvtnPrceRngBgnRate: '-3', rsrvtnPrceRngEndRate: '+3' })).toBe(3);
  });

  it('±2% 공고', () => {
    expect(reserveRangePercent({ rsrvtnPrceRngBgnRate: '-2', rsrvtnPrceRngEndRate: '+2' })).toBe(2);
  });

  it('값이 없거나 숫자가 아니면 기본 3%', () => {
    expect(reserveRangePercent(null)).toBe(3);
    expect(reserveRangePercent({})).toBe(3);
    expect(reserveRangePercent({ rsrvtnPrceRngBgnRate: 'abc' })).toBe(3);
  });

  it('0 이나 비정상적으로 큰 범위(>10%)는 기본 3%', () => {
    expect(reserveRangePercent({ rsrvtnPrceRngBgnRate: '0', rsrvtnPrceRngEndRate: '0' })).toBe(3);
    expect(reserveRangePercent({ rsrvtnPrceRngBgnRate: '-30', rsrvtnPrceRngEndRate: '+30' })).toBe(3);
  });
});

describe('targetReserveRates', () => {
  it('±3% 공고: 밴드 98.25%~99.25%, 목표 98.75% (기본 밴드)', () => {
    const rates = targetReserveRates(3, DEFAULT_STRATEGY_BAND);

    expect(rates.low).toBeCloseTo(0.9825, 4);
    expect(rates.target).toBeCloseTo(0.9875, 4);
    expect(rates.high).toBeCloseTo(0.9925, 4);
  });

  it('±2% 공고: 범위에 비례해 밴드가 좁아진다', () => {
    const rates = targetReserveRates(2, DEFAULT_STRATEGY_BAND);

    expect(rates.low).toBeCloseTo(0.98833, 4);
    expect(rates.target).toBeCloseTo(0.99167, 4);
    expect(rates.high).toBeCloseTo(0.995, 4);
  });

  it('서버가 준 밴드 비율을 그대로 적용한다', () => {
    const rates = targetReserveRates(3, { lowRatio: -0.7083, highRatio: -0.375, targetRatio: -0.5417 });

    expect(rates.low).toBeCloseTo(0.97875, 4);
    expect(rates.target).toBeCloseTo(0.98375, 4);
    expect(rates.high).toBeCloseTo(0.98875, 4);
  });

  it('low ≤ target ≤ high 가 깨진 밴드는 기본 밴드로 대체한다', () => {
    const rates = targetReserveRates(3, { lowRatio: -0.2, highRatio: -0.6, targetRatio: -0.4 });

    expect(rates.target).toBeCloseTo(0.9875, 4);
  });
});

describe('isNonStandardSucsfbidMethod', () => {
  it('관리규정외 수기심사는 추천 밴드를 적용할 수 없는 낙찰방법', () => {
    expect(isNonStandardSucsfbidMethod('적격심사제-관리규정외 수기심사(총점입력)')).toBe(true);
  });

  it('일반 적격심사는 표준', () => {
    expect(isNonStandardSucsfbidMethod('적격심사제-추정가격 10억원 미만 3억원 이상')).toBe(false);
    expect(isNonStandardSucsfbidMethod(undefined)).toBe(false);
  });
});

describe('toStrategyBand (서버 응답 → 밴드)', () => {
  it('정상 응답은 비율과 메타 정보를 그대로 옮긴다', () => {
    const band = toStrategyBand({
      low_ratio: -0.7083, high_ratio: -0.375, target_ratio: -0.5417,
      source: 'computed', computed_at: '2026-12-01T04:00:00+09:00',
      sample_bids: 312, current_edge: 1.27, center_edge: 0.86,
    });

    expect(band.ratios).toEqual({ lowRatio: -0.7083, highRatio: -0.375, targetRatio: -0.5417 });
    expect(band.source).toBe('computed');
    expect(band.sampleBids).toBe(312);
    expect(band.currentEdge).toBe(1.27);
  });

  it('응답이 없거나 비율이 깨졌으면 기본 밴드', () => {
    expect(toStrategyBand(null).ratios).toEqual(DEFAULT_STRATEGY_BAND);
    expect(toStrategyBand(null).source).toBe('default');
    const broken = toStrategyBand({ low_ratio: 0.5, high_ratio: -0.5, target_ratio: 0, source: 'computed' });
    expect(broken.ratios).toEqual(DEFAULT_STRATEGY_BAND);
    expect(broken.source).toBe('default');
  });
});

describe('밴드 검증·근거 문구 (리뷰 반영)', () => {
  it('폭이 0인 밴드는 깨진 밴드로 보고 기본 밴드', () => {
    const band = toStrategyBand({ low_ratio: -0.4, high_ratio: -0.4, target_ratio: -0.4, source: 'computed' });
    expect(band.source).toBe('default');
  });

  it('서버 계산 밴드는 계산 월·표본·성과를 보여준다', () => {
    const text = describeBandBasis(toStrategyBand({
      low_ratio: -0.5833, high_ratio: -0.25, target_ratio: -0.4167, source: 'computed',
      computed_at: '2026-12-01T04:00:00+09:00', sample_bids: 312, current_edge: 1.27, center_edge: 0.86,
    }));
    expect(text).toBe('2026-12 재계산 · 표본 312건 · 낙찰확률 x1.27 (100% 부근 x0.86)');
  });

  it('서버 계산 밴드인데 계산 시각이 없어도 기본 밴드 문구로 오인하지 않는다', () => {
    const text = describeBandBasis(toStrategyBand({
      low_ratio: -0.5833, high_ratio: -0.25, target_ratio: -0.4167, source: 'computed',
      computed_at: null, sample_bids: 40,
    }));
    expect(text).toBe('서버 재계산 · 표본 40건');
  });

  it('기본 밴드는 백테스트 근거를 보여준다', () => {
    expect(describeBandBasis(toStrategyBand(null))).toContain('2026 투찰 379건 백테스트');
  });
});

describe('isReserveRangeKnown', () => {
  it('공고에 예비가격 범위가 있으면 true, 없거나 비정상이면 false', () => {
    expect(isReserveRangeKnown({ rsrvtnPrceRngBgnRate: '-2', rsrvtnPrceRngEndRate: '+2' })).toBe(true);
    expect(isReserveRangeKnown(null)).toBe(false);
    expect(isReserveRangeKnown({ rsrvtnPrceRngBgnRate: '0' })).toBe(false);
  });
});
