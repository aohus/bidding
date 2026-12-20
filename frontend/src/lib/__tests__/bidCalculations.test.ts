import { describe, it, expect } from 'vitest';
import { calculateOptimalBidPrice, FIXED_MARGIN } from '../bidCalculations';
import { BidAValueItem } from '@/types/bid';

const makeAValueItem = (overrides: Partial<BidAValueItem> = {}): BidAValueItem => ({
  bidNtceNo: '20260101001',
  bssamt: '1000000000',
  sftyMngcst: '10000000',
  sftyChckMngcst: '5000000',
  rtrfundNon: '3000000',
  mrfnHealthInsrprm: '2000000',
  npnInsrprm: '1500000',
  odsnLngtrmrcprInsrprm: '500000',
  envCnsrvcst: '1000000',
  qltyMngcstAObjYn: 'N',
  qltyMngcst: '0',
  smkpAmtYn: 'N',
  smkpAmt: '0',
  rsrvtnPrceRngBgnRate: '-3',
  rsrvtnPrceRngEndRate: '+3',
  ...overrides,
});

const defaultInput = () => ({
  basisAmount: '1000000000' as string | number | undefined | null,
  fallbackBasisAmount: undefined as string | number | undefined | null,
  aValueItem: makeAValueItem(),
  sucsfbidLwltRate: '87.745' as string | undefined,
});

// 공식 자체를 검증할 때는 사정율 100% 를 수동 지정해 밴드 영향을 없앤다.
const atPar = () => ({ ...defaultInput(), expectedReserveRate: 1.0 });

describe('calculateOptimalBidPrice (공식)', () => {
  describe('정상 계산 (ok: true)', () => {
    it('추정 낙찰하한가 = round((expectedPresumedPrice - aValue) × lowerLimitRate/100 + aValue)', () => {
      const result = calculateOptimalBidPrice(atPar());
      if (!result.ok) throw new Error('expected ok');

      // A값 = 10M+5M+3M+2M+1.5M+0.5M+1M = 23,000,000
      expect(result.aValue).toBe(23_000_000);
      expect(result.lowerLimitRate).toBe(87.745);
      expect(result.basisAmount).toBe(1_000_000_000);

      const expectedLowerBound = Math.round(
        ((1_000_000_000 - 23_000_000) * 87.745) / 100 + 23_000_000,
      );
      expect(result.estimatedLowerBound).toBe(expectedLowerBound);
    });

    it('추천 투찰금액 = 추정 낙찰하한가 (default marginWon=0)', () => {
      const result = calculateOptimalBidPrice(defaultInput());
      if (!result.ok) throw new Error('expected ok');

      expect(result.optimalBidPrice).toBe(result.estimatedLowerBound);
      // FIXED_MARGIN export 호환성 유지 (deprecated, default marginWon=0)
      expect(FIXED_MARGIN).toBe(1000);
    });

    it('낙찰하한율 90% 검증', () => {
      const result = calculateOptimalBidPrice({ ...atPar(), sucsfbidLwltRate: '90' });
      if (!result.ok) throw new Error('expected ok');

      // (1,000,000,000 - 23,000,000) × 0.90 + 23,000,000 = 902,300,000
      expect(result.estimatedLowerBound).toBe(902_300_000);
      expect(result.optimalBidPrice).toBe(902_300_000);
    });

    it('A값이 0일 때: optimalBidPrice = round(basisAmount × lowerLimitRate/100)', () => {
      const result = calculateOptimalBidPrice({ ...atPar(), aValueItem: null });
      if (!result.ok) throw new Error('expected ok');

      expect(result.aValue).toBe(0);
      const expected = Math.round((1_000_000_000 * 87.745) / 100);
      expect(result.estimatedLowerBound).toBe(expected);
      expect(result.optimalBidPrice).toBe(expected);
    });

    it('round 반올림 경계 검증 (87.7451% × 1억)', () => {
      const result = calculateOptimalBidPrice({
        ...atPar(),
        basisAmount: '100000001',
        aValueItem: null,
        sucsfbidLwltRate: '87.7451',
      });
      if (!result.ok) throw new Error('expected ok');

      const raw = (100_000_001 * 87.7451) / 100;
      expect(result.estimatedLowerBound).toBe(Math.round(raw));
      expect(result.optimalBidPrice).toBe(Math.round(raw));
    });

    it('qltyMngcst와 smkpAmt가 Y이면 A값에 포함', () => {
      const result = calculateOptimalBidPrice({
        ...defaultInput(),
        aValueItem: makeAValueItem({
          qltyMngcstAObjYn: 'Y',
          qltyMngcst: '2000000',
          smkpAmtYn: 'Y',
          smkpAmt: '3000000',
        }),
      });
      if (!result.ok) throw new Error('expected ok');

      expect(result.aValue).toBe(28_000_000);
    });

    it('sucsfbidLwltRate 없으면 87.745 기본값', () => {
      const result = calculateOptimalBidPrice({ ...defaultInput(), sucsfbidLwltRate: undefined });
      if (!result.ok) throw new Error('expected ok');

      expect(result.lowerLimitRate).toBe(87.745);
    });

    it('margin 표기 = "없음" (default marginWon=0)', () => {
      const result = calculateOptimalBidPrice(defaultInput());
      if (!result.ok) throw new Error('expected ok');

      expect(result.margin).toBe('없음');
    });

    it('expectedReserveRate=0.97 수동 지정 시 추정 예정가격 = basisAmount × 0.97', () => {
      const result = calculateOptimalBidPrice({ ...defaultInput(), expectedReserveRate: 0.97 });
      if (!result.ok) throw new Error('expected ok');

      expect(result.expectedReserveRate).toBe(0.97);
      expect(result.targetRateSource).toBe('manual');
      expect(result.expectedPresumedPrice).toBe(Math.round(1_000_000_000 * 0.97));
    });

    it('expectedReserveRate=1.03 수동 지정 시 추정 예정가격 = basisAmount × 1.03', () => {
      const result = calculateOptimalBidPrice({ ...defaultInput(), expectedReserveRate: 1.03 });
      if (!result.ok) throw new Error('expected ok');

      expect(result.expectedReserveRate).toBe(1.03);
      expect(result.expectedPresumedPrice).toBe(Math.round(1_000_000_000 * 1.03));
    });

    it('marginWon=1000 옵션 시 optimalBidPrice = estimatedLowerBound + 1000 + margin="+1,000원"', () => {
      const result = calculateOptimalBidPrice({ ...defaultInput(), marginWon: 1000 });
      if (!result.ok) throw new Error('expected ok');

      expect(result.optimalBidPrice).toBe(result.estimatedLowerBound + 1000);
      expect(result.margin).toBe('+1,000원');
      expect(result.note).toBe('낙찰하한가 + 1,000원 전략');
    });

    it('expectedReserveRate는 퍼센트 소수 셋째자리 기준으로 반올림 적용', () => {
      const result = calculateOptimalBidPrice({ ...defaultInput(), expectedReserveRate: 0.9987654 });
      if (!result.ok) throw new Error('expected ok');

      expect(result.expectedReserveRate).toBe(0.99877);
      expect(result.expectedPresumedPrice).toBe(Math.round(1_000_000_000 * 0.99877));
    });

    it('expectedReserveRate=0.97일 때 estimatedLowerBound 정확히 계산', () => {
      const result = calculateOptimalBidPrice({ ...defaultInput(), expectedReserveRate: 0.97 });
      if (!result.ok) throw new Error('expected ok');

      const expectedPresumedPrice = Math.round(1_000_000_000 * 0.97);
      const expected = Math.round(
        ((expectedPresumedPrice - 23_000_000) * 87.745) / 100 + 23_000_000,
      );
      expect(result.estimatedLowerBound).toBe(expected);
    });
  });

  describe('입력 검증 (sanitization)', () => {
    it.each([
      ['음수', -0.5],
      ['0', 0],
      ['NaN', NaN],
    ])('수동 사정율이 %s 이면 밴드 목표 사정율로 대체', (_label, rate) => {
      const result = calculateOptimalBidPrice({ ...defaultInput(), expectedReserveRate: rate });
      if (!result.ok) throw new Error('expected ok');

      expect(result.expectedReserveRate).toBe(0.9875);
      expect(result.targetRateSource).toBe('strategy_band');
    });

    it('expectedReserveRate가 너무 크면 1.5로 클램프', () => {
      const result = calculateOptimalBidPrice({ ...defaultInput(), expectedReserveRate: 5.0 });
      if (!result.ok) throw new Error('expected ok');

      expect(result.expectedReserveRate).toBe(1.5);
    });

    it('expectedReserveRate가 너무 작으면 0.5로 클램프', () => {
      const result = calculateOptimalBidPrice({ ...defaultInput(), expectedReserveRate: 0.1 });
      if (!result.ok) throw new Error('expected ok');

      expect(result.expectedReserveRate).toBe(0.5);
    });

    it('marginWon이 음수면 0으로 클램프', () => {
      const result = calculateOptimalBidPrice({ ...defaultInput(), marginWon: -5000 });
      if (!result.ok) throw new Error('expected ok');

      expect(result.optimalBidPrice).toBe(result.estimatedLowerBound);
      expect(result.margin).toBe('없음');
    });

    it('marginWon이 NaN이면 0으로 fallback', () => {
      const result = calculateOptimalBidPrice({ ...defaultInput(), marginWon: NaN });
      if (!result.ok) throw new Error('expected ok');

      expect(result.optimalBidPrice).toBe(result.estimatedLowerBound);
    });
  });
});

describe('추천 사정율 밴드 (경쟁 밀집 회피)', () => {
  const aValue = 23_000_000;
  const lb = (presumed: number) => Math.round(((presumed - aValue) * 87.745) / 100 + aValue);

  it('사정율을 지정하지 않으면 ±3% 공고의 목표 사정율 98.75% 로 추천한다', () => {
    const result = calculateOptimalBidPrice(defaultInput());
    if (!result.ok) throw new Error('expected ok');

    expect(result.targetRateSource).toBe('strategy_band');
    expect(result.reserveRangePercent).toBe(3);
    expect(result.expectedReserveRate).toBe(0.9875);
    expect(result.expectedPresumedPrice).toBe(987_500_000);
    expect(result.optimalBidPrice).toBe(lb(987_500_000));
  });

  it('추천 구간 = 밴드 양끝 사정율(98.25%~99.25%)의 낙찰하한가', () => {
    const result = calculateOptimalBidPrice(defaultInput());
    if (!result.ok) throw new Error('expected ok');

    expect(result.reserveRateBand.low).toBeCloseTo(0.9825, 4);
    expect(result.reserveRateBand.high).toBeCloseTo(0.9925, 4);
    expect(result.recommendedRange.low).toBe(lb(Math.round(1_000_000_000 * result.reserveRateBand.low)));
    expect(result.recommendedRange.high).toBe(lb(Math.round(1_000_000_000 * result.reserveRateBand.high)));
    expect(result.recommendedRange.low).toBeLessThan(result.optimalBidPrice);
    expect(result.optimalBidPrice).toBeLessThan(result.recommendedRange.high);
  });

  it('±2% 공고는 범위에 비례한 밴드(목표 99.167%)를 쓴다', () => {
    const result = calculateOptimalBidPrice({
      ...defaultInput(),
      aValueItem: makeAValueItem({ rsrvtnPrceRngBgnRate: '-2', rsrvtnPrceRngEndRate: '+2' }),
    });
    if (!result.ok) throw new Error('expected ok');

    expect(result.reserveRangePercent).toBe(2);
    expect(result.expectedReserveRate).toBe(0.99167);
  });

  it('서버가 재계산한 밴드를 주면 그 밴드로 추천한다', () => {
    const result = calculateOptimalBidPrice({
      ...defaultInput(),
      strategyBand: { lowRatio: -0.7083, highRatio: -0.375, targetRatio: -0.5417 },
    });
    if (!result.ok) throw new Error('expected ok');

    expect(result.expectedReserveRate).toBe(0.98375);
  });

  it('관리규정외 수기심사 공고는 추천가를 계산하지 않는다', () => {
    const result = calculateOptimalBidPrice({
      ...defaultInput(),
      sucsfbidMthdNm: '적격심사제-관리규정외 수기심사(총점입력)',
    });

    expect(result.ok).toBe(false);
    if (result.ok) throw new Error('expected not ok');
    expect(result.error).toContain('관리규정외 수기심사');
  });

  it('예비가격 범위를 모르면 ±3% 가정임을 결과에 남긴다', () => {
    const known = calculateOptimalBidPrice(defaultInput());
    const assumed = calculateOptimalBidPrice({ ...defaultInput(), aValueItem: null });
    if (!known.ok || !assumed.ok) throw new Error('expected ok');

    expect(known.reserveRangeAssumed).toBe(false);
    expect(assumed.reserveRangeAssumed).toBe(true);
    expect(assumed.reserveRangePercent).toBe(3);
  });

  it('수동 사정율을 지정해도 추천 구간은 밴드 기준을 유지한다', () => {
    const result = calculateOptimalBidPrice({ ...defaultInput(), expectedReserveRate: 1.0 });
    if (!result.ok) throw new Error('expected ok');

    expect(result.reserveRateBand.low).toBeCloseTo(0.9825, 4);
    expect(result.reserveRateBand.high).toBeCloseTo(0.9925, 4);
  });
});
describe('calculateOptimalBidPrice (기초금액 fallback·에러)', () => {
  describe('fallback (배정예산금액)', () => {
    it('bssamt 없으면 fallbackBasisAmount를 사용', () => {
      const result = calculateOptimalBidPrice({
        ...defaultInput(),
        basisAmount: undefined,
        fallbackBasisAmount: '500000000',
        aValueItem: makeAValueItem({ bssamt: undefined }),
      });
      if (!result.ok) throw new Error('expected ok');

      expect(result.basisAmount).toBe(500_000_000);
      expect(result.usedFallback).toBe(true);
    });

    it('bssamt가 0이면 fallbackBasisAmount를 사용', () => {
      const result = calculateOptimalBidPrice({
        ...defaultInput(),
        basisAmount: '0',
        fallbackBasisAmount: '500000000',
        aValueItem: makeAValueItem({ bssamt: '0' }),
      });
      if (!result.ok) throw new Error('expected ok');

      expect(result.usedFallback).toBe(true);
      expect(result.basisAmount).toBe(500_000_000);
    });
  });

  describe('에러 케이스 (ok: false)', () => {
    it('basisAmount와 fallbackBasisAmount 모두 없으면 에러', () => {
      const result = calculateOptimalBidPrice({
        ...defaultInput(),
        basisAmount: undefined,
        fallbackBasisAmount: undefined,
      });

      expect(result.ok).toBe(false);
      if (!result.ok) expect(result.error).toContain('기초금액');
    });

    it('basisAmount가 빈 문자열이고 fallback도 없으면 에러', () => {
      const result = calculateOptimalBidPrice({
        ...defaultInput(),
        basisAmount: '',
        fallbackBasisAmount: undefined,
      });

      expect(result.ok).toBe(false);
    });

    it('basisAmount가 NaN이고 fallback도 없으면 에러', () => {
      const result = calculateOptimalBidPrice({
        ...defaultInput(),
        basisAmount: NaN,
        fallbackBasisAmount: undefined,
      });

      expect(result.ok).toBe(false);
    });
  });
});

describe('투찰률 (나라장터 기준 = 투찰금액 ÷ 예정가격)', () => {
  // 회귀: R26BK01894438 "2027년 화산체육공원 Par3, 9홀 잔디관리 공사"
  // 계산기는 90.569% (기초금액 대비) 로 표시했지만 나라장터 개찰결과의 투찰률은
  // 예정가격 대비라 같은 금액대가 91.4% 로 보였다.
  const hwasanInput = () => ({
    basisAmount: '234985000',
    fallbackBasisAmount: undefined,
    aValueItem: makeAValueItem({
      bssamt: '234985000',
      sftyMngcst: '4064081',
      sftyChckMngcst: '0',
      rtrfundNon: '2425866',
      mrfnHealthInsrprm: '3791734',
      npnInsrprm: '5009941',
      odsnLngtrmrcprInsrprm: '498233',
      envCnsrvcst: '0',
      qltyMngcstAObjYn: 'Y',
      qltyMngcst: '0',
    }),
    sucsfbidLwltRate: '89.745',
  });

  it('bidRate 는 추천 투찰금액 ÷ 추정 예정가격 (기초금액 대비가 아님)', () => {
    const result = calculateOptimalBidPrice({ ...hwasanInput(), expectedReserveRate: 1.0015 });
    if (!result.ok) throw new Error('expected ok');

    const expected = Number(((result.optimalBidPrice / result.expectedPresumedPrice) * 100).toFixed(3));
    expect(result.bidRate).toBe(expected);
    // 기존 표시값(기초금액 대비 90.569%)과 달라야 한다
    expect(result.bidRate).not.toBe(90.569);
    expect(result.basisBidRate).toBe(90.569);
  });

  it('사정율을 정확히 맞히면 bidRate 가 나라장터 개찰결과 투찰률과 일치한다', () => {
    // 실제 예정가격 232,544,150 / 기초금액 234,985,000 = 0.98961
    const result = calculateOptimalBidPrice({ ...hwasanInput(), expectedReserveRate: 0.98961 });
    if (!result.ok) throw new Error('expected ok');

    // 나라장터와 같은 정의로 실제 예정가격 대비 투찰률 계산
    const naraRate = Number(((result.optimalBidPrice / 232_544_150) * 100).toFixed(3));
    expect(result.bidRate).toBeCloseTo(naraRate, 2);
    // 1위 업체(210,326,300원)의 나라장터 투찰률 90.445% 와 낙찰하한 근처에서 일치
    expect(result.bidRate).toBeCloseTo(90.44, 1);
  });

  it('사정율 100% 를 지정하면 bidRate 와 basisBidRate 가 같다', () => {
    const result = calculateOptimalBidPrice({ ...hwasanInput(), expectedReserveRate: 1.0 });
    if (!result.ok) throw new Error('expected ok');

    expect(result.bidRate).toBe(result.basisBidRate);
  });
});
