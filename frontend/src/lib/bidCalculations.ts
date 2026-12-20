import { BidCalculationResult, BidAValueItem, TargetRateSource } from '@/types/bid';
import {
  DEFAULT_STRATEGY_BAND,
  StrategyBandRatios,
  isNonStandardSucsfbidMethod,
  isReserveRangeKnown,
  reserveRangePercent,
  targetReserveRates,
} from '@/lib/bidStrategy';

/**
 * 적격심사제 최적 투찰가 계산 (NEW 공식)
 *
 * Step 1: aValue = 구성항목 합산
 * Step 2: lowerLimitRate = bid.sucsfbidLwltRate || 87.745
 * Step 3: expectedReserveRate (목표 사정율) — 기본은 경쟁 밀집 회피 밴드의 목표(bidStrategy).
 *         사정율은 예측 불가(순수 추첨)라 '예상'이 아니라 '어디에 베팅할지'를 정하는 값이다.
 *         수동 지정 시 검증 후 [MIN, MAX] 클램프.
 * Step 4: expectedPresumedPrice (추정 예정가격) = round(basisAmount × expectedReserveRate)
 * Step 5: estimatedLowerBound = round((expectedPresumedPrice - aValue) × lowerLimitRate/100 + aValue)
 * Step 6: optimalBidPrice = estimatedLowerBound + marginWon (default 0, 음수 차단)
 * Step 7: recommendedRange — 밴드 양끝 사정율의 낙찰하한가 (추천 투찰 구간)
 * Step 8: bidRate (투찰률) = optimalBidPrice ÷ expectedPresumedPrice
 *         나라장터 개찰결과의 투찰률(bidprcrt)은 예정가격 대비이므로 같은 분모를 쓴다.
 *         basisBidRate 는 기초금액 대비 비율(참고용).
 */

/**
 * @deprecated default marginWon=0 으로 변경. 안전 마진 적용 시 input.marginWon 사용.
 * 기존 import 호환성을 위해 export 유지.
 */
export const FIXED_MARGIN = 1000;

const RESERVE_RATE_MIN = 0.5;
const RESERVE_RATE_MAX = 1.5;
const RESERVE_RATE_DECIMALS = 5;
const DEFAULT_LOWER_LIMIT_RATE = 87.745;
const DEFAULT_MARGIN_WON = 0;
const BID_RATE_DECIMALS = 3;

function safeNum(value: string | number | undefined | null): number | null {
  if (value == null || value === '') return null;
  const n = Number(value);
  return isFinite(n) ? n : null;
}

function parseA(aValueItem: BidAValueItem): number {
  const p = (val: string | undefined) => safeNum(val) ?? 0;

  const baseA =
    p(aValueItem.sftyMngcst) +
    p(aValueItem.sftyChckMngcst) +
    p(aValueItem.rtrfundNon) +
    p(aValueItem.mrfnHealthInsrprm) +
    p(aValueItem.npnInsrprm) +
    p(aValueItem.odsnLngtrmrcprInsrprm) +
    p(aValueItem.envCnsrvcst);

  const qltyA = aValueItem.qltyMngcstAObjYn === 'Y' ? p(aValueItem.qltyMngcst) : 0;
  const smkpA = aValueItem.smkpAmtYn === 'Y' ? p(aValueItem.smkpAmt) : 0;

  return baseA + qltyA + smkpA;
}

function buildNote(marginWon: number): string {
  if (marginWon === 0) {
    return '목표 사정율 낙찰하한가 전략';
  }
  return `낙찰하한가 + ${marginWon.toLocaleString()}원 전략`;
}

function buildMargin(marginWon: number): string {
  if (marginWon === 0) {
    return '없음';
  }
  return `+${marginWon.toLocaleString()}원`;
}

function roundRate(value: number): number {
  return Number(value.toFixed(RESERVE_RATE_DECIMALS));
}

/** 수동 지정 사정율. 유효하지 않으면 null (→ 밴드 목표 사용). */
function sanitizeManualRate(value: number | undefined): number | null {
  if (value == null || !isFinite(value) || value <= 0) {
    return null;
  }
  return roundRate(Math.min(Math.max(value, RESERVE_RATE_MIN), RESERVE_RATE_MAX));
}

function sanitizeMargin(value: number | undefined): number {
  if (value == null || !isFinite(value) || value < 0) {
    return DEFAULT_MARGIN_WON;
  }
  return value;
}

function toPercent(numerator: number, denominator: number): number {
  return Number(((numerator / denominator) * 100).toFixed(BID_RATE_DECIMALS));
}

interface CalcInput {
  basisAmount: string | number | undefined | null;
  fallbackBasisAmount: string | number | undefined | null;
  aValueItem: BidAValueItem | null | undefined;
  sucsfbidLwltRate: string | undefined;
  /** 낙찰방법명 — 관리규정외 수기심사 등은 추천가를 계산하지 않는다. */
  sucsfbidMthdNm?: string;
  /** 서버가 월 1회 재계산한 밴드. 없으면 기본 밴드. */
  strategyBand?: StrategyBandRatios;
  /** 목표 사정율 수동 지정 (지정 시 밴드 목표 대신 사용). */
  expectedReserveRate?: number;
  marginWon?: number;
}

export function calculateOptimalBidPrice(input: CalcInput): BidCalculationResult {
  if (isNonStandardSucsfbidMethod(input.sucsfbidMthdNm)) {
    return {
      ok: false,
      error: `${input.sucsfbidMthdNm} — 공고 하한율과 실제 심사 기준이 달라 추천 투찰금액을 계산하지 않습니다. 공고문의 심사 기준을 확인하세요.`,
    };
  }

  // Step 0: basisAmount 검증 (없으면 배정예산금액 fallback)
  const rawBasis = safeNum(input.basisAmount);
  const fallbackBasis = safeNum(input.fallbackBasisAmount);
  const usedFallback = (rawBasis == null || rawBasis <= 0) && fallbackBasis != null && fallbackBasis > 0;
  const basisAmount = (rawBasis != null && rawBasis > 0) ? rawBasis : fallbackBasis;
  if (basisAmount == null || basisAmount <= 0) {
    return { ok: false, error: '기초금액을 확인할 수 없습니다. 공고 원문을 확인하세요.' };
  }

  // Step 1: A값
  const aValue = input.aValueItem ? parseA(input.aValueItem) : 0;

  // Step 2: 낙찰하한율
  const lowerLimitRate = safeNum(input.sucsfbidLwltRate) ?? DEFAULT_LOWER_LIMIT_RATE;

  // Step 3: 목표 사정율 — 수동 지정이 유효하면 그것, 아니면 밴드 목표
  const rangePercent = reserveRangePercent(input.aValueItem);
  const bandRates = targetReserveRates(rangePercent, input.strategyBand ?? DEFAULT_STRATEGY_BAND);
  const manualRate = sanitizeManualRate(input.expectedReserveRate);
  const expectedReserveRate = manualRate ?? roundRate(bandRates.target);
  const targetRateSource: TargetRateSource = manualRate != null ? 'manual' : 'strategy_band';

  // Step 4: 추정 예정가격 = round(기초금액 × 예상 사정율)
  const expectedPresumedPrice = Math.round(basisAmount * expectedReserveRate);

  // Step 5: 추정 낙찰하한가 = round((추정 예정가격 - A값) × 낙찰하한율 + A값)
  const lowerBound = (presumedPrice: number) =>
    Math.round(((presumedPrice - aValue) * lowerLimitRate) / 100 + aValue);

  const estimatedLowerBound = lowerBound(expectedPresumedPrice);

  // Step 6: 최적 투찰금액 = 추정 낙찰하한가 + marginWon (음수 차단)
  const marginWon = sanitizeMargin(input.marginWon);
  const optimalBidPrice = estimatedLowerBound + marginWon;

  // Step 7: 추천 구간 — 밴드 양끝 사정율의 낙찰하한가 (+ 마진)
  const recommendedRange = {
    low: lowerBound(Math.round(basisAmount * bandRates.low)) + marginWon,
    high: lowerBound(Math.round(basisAmount * bandRates.high)) + marginWon,
  };

  return {
    ok: true,
    optimalBidPrice,
    estimatedLowerBound,
    recommendedRange,
    reserveRateBand: { low: bandRates.low, high: bandRates.high },
    reserveRangePercent: rangePercent,
    reserveRangeAssumed: !isReserveRangeKnown(input.aValueItem),
    basisAmount,
    usedFallback,
    aValue,
    lowerLimitRate,
    expectedPresumedPrice,
    expectedReserveRate,
    targetRateSource,
    bidRate: toPercent(optimalBidPrice, expectedPresumedPrice),
    basisBidRate: toPercent(optimalBidPrice, basisAmount),
    margin: buildMargin(marginWon),
    note: buildNote(marginWon),
  };
}
