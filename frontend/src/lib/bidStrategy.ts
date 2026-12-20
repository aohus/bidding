/**
 * 추천 투찰 사정율 밴드 (경쟁 밀집 회피 전략)
 *
 * 2026 투찰 379건 백테스트 결론:
 * - 사정율(예정가격 ÷ 기초금액)은 예비가격 추첨이라 예측할 수 없다.
 * - 경쟁 투찰은 사정율 100% 부근에 몰려 있어, 그 아래 "왼쪽 어깨" 구간에 베팅하면
 *   낙찰 확률이 공정몫(1/참여자수) 대비 약 1.26배 (중앙 투찰은 0.87배).
 *
 * 밴드는 예비가격 범위 R(%)에 대한 비율로 표현한다.
 *   사정율 = 1 + ratio × R / 100   (예: R=3, ratio=-0.5833 → 98.25%)
 * 서버가 월 1회 재계산한 밴드를 주면 그것을, 없으면 기본 밴드를 쓴다.
 */

import type { StrategyBandResponse } from '@/types/bid';

export interface StrategyBandRatios {
  lowRatio: number;
  highRatio: number;
  targetRatio: number;
}

export interface ReserveRateTargets {
  low: number;
  target: number;
  high: number;
}

export const DEFAULT_STRATEGY_BAND: StrategyBandRatios = {
  lowRatio: -0.5833,
  highRatio: -0.25,
  targetRatio: -0.4167,
};

export const DEFAULT_RESERVE_RANGE_PERCENT = 3;
const MAX_RESERVE_RANGE_PERCENT = 10;

const NON_STANDARD_METHOD_KEYWORDS = ['관리규정외', '수기심사'];

interface ReserveRangeSource {
  rsrvtnPrceRngBgnRate?: string;
  rsrvtnPrceRngEndRate?: string;
}

function parseRate(value: string | undefined): number | null {
  if (value == null || value.trim() === '') return null;
  const n = Number(value.replace('+', ''));
  return Number.isFinite(n) ? Math.abs(n) : null;
}

function noticeReserveRange(source: ReserveRangeSource | null | undefined): number | null {
  const candidates = [parseRate(source?.rsrvtnPrceRngBgnRate), parseRate(source?.rsrvtnPrceRngEndRate)]
    .filter((v): v is number => v != null);
  const range = candidates.length > 0 ? Math.max(...candidates) : null;
  if (range == null || range <= 0 || range > MAX_RESERVE_RANGE_PERCENT) {
    return null;
  }
  return range;
}

/** 예비가격 범위(±R%)의 R. 알 수 없거나 비정상이면 기본 3%. */
export function reserveRangePercent(source: ReserveRangeSource | null | undefined): number {
  return noticeReserveRange(source) ?? DEFAULT_RESERVE_RANGE_PERCENT;
}

/** 공고에서 예비가격 범위를 확인했는지 (false 면 ±3% 가정). */
export function isReserveRangeKnown(source: ReserveRangeSource | null | undefined): boolean {
  return noticeReserveRange(source) != null;
}

function isValidBand(band: StrategyBandRatios): boolean {
  const values = [band.lowRatio, band.targetRatio, band.highRatio];
  return (
    values.every((v) => Number.isFinite(v) && Math.abs(v) <= 1) &&
    band.lowRatio < band.highRatio &&
    band.lowRatio <= band.targetRatio &&
    band.targetRatio <= band.highRatio
  );
}

/** 밴드 비율 → 사정율 (low/target/high). 깨진 밴드는 기본 밴드로 대체. */
export function targetReserveRates(rangePercent: number, band: StrategyBandRatios): ReserveRateTargets {
  const safeBand = isValidBand(band) ? band : DEFAULT_STRATEGY_BAND;
  const toRate = (ratio: number) => 1 + (ratio * rangePercent) / 100;
  return {
    low: toRate(safeBand.lowRatio),
    target: toRate(safeBand.targetRatio),
    high: toRate(safeBand.highRatio),
  };
}

export interface StrategyBand {
  ratios: StrategyBandRatios;
  source: 'computed' | 'default';
  computedAt: string | null;
  sampleBids: number | null;
  currentEdge: number | null;
  centerEdge: number | null;
}

export const DEFAULT_BAND_INFO: StrategyBand = {
  ratios: DEFAULT_STRATEGY_BAND,
  source: 'default',
  computedAt: null,
  sampleBids: null,
  currentEdge: null,
  centerEdge: null,
};

/** 서버 응답 검증 → 밴드. 없거나 깨진 응답은 기본 밴드. */
export function toStrategyBand(response: StrategyBandResponse | null | undefined): StrategyBand {
  if (!response) return DEFAULT_BAND_INFO;
  const ratios: StrategyBandRatios = {
    lowRatio: response.low_ratio,
    highRatio: response.high_ratio,
    targetRatio: response.target_ratio,
  };
  if (!isValidBand(ratios)) return DEFAULT_BAND_INFO;
  return {
    ratios,
    source: response.source === 'computed' ? 'computed' : 'default',
    computedAt: response.computed_at ?? null,
    sampleBids: response.sample_bids ?? null,
    currentEdge: response.current_edge ?? null,
    centerEdge: response.center_edge ?? null,
  };
}

// 기본 밴드의 근거 (notebooks/report/bid_strategy/backtest.py, 2026-12)
const DEFAULT_BAND_EVIDENCE = '기본 밴드 · 2026 투찰 379건 백테스트 · 낙찰확률 x1.25 (100% 부근 x0.88)';

function computedMonth(computedAt: string | null): string | null {
  if (!computedAt) return null;
  const date = new Date(computedAt);
  if (Number.isNaN(date.getTime())) return null;
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit' })
    .formatToParts(date);
  const year = parts.find((p) => p.type === 'year')?.value;
  const month = parts.find((p) => p.type === 'month')?.value;
  return year && month ? `${year}-${month}` : null;
}

/** 밴드 근거 문구 — 서버 재계산 결과(월·표본·성과) 또는 기본 밴드의 백테스트 근거. */
export function describeBandBasis(band: StrategyBand): string {
  if (band.source !== 'computed') return DEFAULT_BAND_EVIDENCE;
  const parts = [`${computedMonth(band.computedAt) ?? '서버'} 재계산`];
  if (band.sampleBids != null) parts.push(`표본 ${band.sampleBids}건`);
  if (band.currentEdge != null) {
    const center = band.centerEdge != null ? ` (100% 부근 x${band.centerEdge.toFixed(2)})` : '';
    parts.push(`낙찰확률 x${band.currentEdge.toFixed(2)}${center}`);
  }
  return parts.join(' · ');
}

/** 공고 하한율과 실제 심사 기준이 다른 낙찰방법 — 추천 밴드를 적용하면 안 된다. */
export function isNonStandardSucsfbidMethod(methodName: string | undefined): boolean {
  if (!methodName) return false;
  return NON_STANDARD_METHOD_KEYWORDS.some((keyword) => methodName.includes(keyword));
}
