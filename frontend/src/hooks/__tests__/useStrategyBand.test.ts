import { describe, it, expect, vi, beforeEach } from 'vitest';

const { getStrategyBand } = vi.hoisted(() => ({ getStrategyBand: vi.fn() }));
vi.mock('@/lib/backendApi', () => ({ backendApi: { getStrategyBand } }));

import { loadStrategyBand, resetStrategyBandCache, STRATEGY_BAND_TTL_MS } from '../useStrategyBand';

const response = {
  low_ratio: -0.5833, high_ratio: -0.25, target_ratio: -0.4167, source: 'computed' as const,
  computed_at: '2026-12-01T04:00:00+09:00', sample_bids: 312, current_edge: 1.27, center_edge: 0.86,
};

describe('loadStrategyBand (세션 캐시)', () => {
  beforeEach(() => {
    getStrategyBand.mockReset();
    resetStrategyBandCache();
  });

  it('유효 시간 안에는 서버를 한 번만 부른다', async () => {
    getStrategyBand.mockResolvedValue(response);

    await loadStrategyBand(0);
    const band = await loadStrategyBand(1000);

    expect(getStrategyBand).toHaveBeenCalledTimes(1);
    expect(band.sampleBids).toBe(312);
  });

  it('유효 시간이 지나면 다시 부른다 (월간 재계산 반영)', async () => {
    getStrategyBand.mockResolvedValue(response);

    await loadStrategyBand(0);
    await loadStrategyBand(STRATEGY_BAND_TTL_MS + 1);

    expect(getStrategyBand).toHaveBeenCalledTimes(2);
  });

  it('실패하면 기본 밴드를 주고 캐시하지 않아 다음에 재시도한다', async () => {
    getStrategyBand.mockRejectedValueOnce(new Error('down')).mockResolvedValueOnce(response);

    const first = await loadStrategyBand(0);
    const second = await loadStrategyBand(10);

    expect(first.source).toBe('default');
    expect(second.source).toBe('computed');
    expect(getStrategyBand).toHaveBeenCalledTimes(2);
  });
});
