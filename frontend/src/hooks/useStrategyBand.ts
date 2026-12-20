import { useEffect, useState } from 'react';
import { backendApi } from '@/lib/backendApi';
import { DEFAULT_BAND_INFO, StrategyBand, toStrategyBand } from '@/lib/bidStrategy';

// 밴드는 월 1회 바뀐다. 한 시간 동안만 재사용해 탭을 오래 열어 둬도 새 밴드를 받는다.
export const STRATEGY_BAND_TTL_MS = 60 * 60 * 1000;

let cached: { promise: Promise<StrategyBand>; fetchedAt: number } | null = null;

export function resetStrategyBandCache(): void {
  cached = null;
}

export function loadStrategyBand(now: number = Date.now()): Promise<StrategyBand> {
  if (cached && now - cached.fetchedAt < STRATEGY_BAND_TTL_MS) {
    return cached.promise;
  }
  const entry = {
    fetchedAt: now,
    promise: backendApi
      .getStrategyBand()
      .then(toStrategyBand)
      .catch(() => {
        if (cached === entry) cached = null; // 실패는 캐시하지 않고 다음 열람 때 재시도
        return DEFAULT_BAND_INFO;
      }),
  };
  cached = entry;
  return entry.promise;
}

/** 추천 사정율 밴드. 조회 전·실패 시 기본 밴드. */
export function useStrategyBand(enabled: boolean): StrategyBand {
  const [band, setBand] = useState<StrategyBand>(DEFAULT_BAND_INFO);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    loadStrategyBand().then((value) => {
      if (!cancelled) setBand(value);
    });
    return () => {
      cancelled = true;
    };
  }, [enabled]);

  return band;
}
