"""추천 사정율 밴드 계산 — DB·네트워크 없는 순수 함수.

배경 (2026 투찰 379건 백테스트):
  - 사정율(예정가격/기초금액)은 예비가격 15개 중 4개 추첨 평균이라 예측할 수 없다.
  - 투찰액 x 는 "그 금액이 낙찰하한가가 되는 사정율" s_x 에 베팅한 것과 같다.
        낙찰하한가 LB(P) = (P - A) * r + A,  P = B * s
        s_x = ((x - A) / r + A) / B
    실제 사정율 s 이하로 베팅한 투찰 중 가장 낮은 금액이 1순위가 되므로,
    s_bet 에 투찰하면 (바로 아래 경쟁자 c, s_bet] 에 실제 사정율이 떨어질 때 낙찰한다.
        P(낙찰) = F(s_bet) - F(c)
  - 경쟁자는 사정율 100% 부근에 몰려 있어 그 아래 "왼쪽 어깨"가 공정몫(1/N) 대비 유리하다.

모든 사정율은 예비가격 범위 R(%) 로 정규화한 u = (s - 1) * 100 / R 공간에서 다룬다.
(±2%·±3% 공고의 사정율 분포가 이 공간에서 거의 같다.)
"""
from __future__ import annotations

import bisect
import statistics
from dataclasses import dataclass, field
from typing import Iterable, Optional, Sequence

# 사정율 누적분포 F(u), u = -1.00, -0.98, ..., 1.00.
# 2026 투찰 368건의 예비가격 15개에서 4개 조합(1365개)을 전부 평균해 풀링한 경험분포.
# 예비가격 추첨 방식이 바뀌지 않는 한 고정 (경쟁자 분포와 달리 매달 재계산할 필요 없음).
_CDF_STEP = 0.02
RESERVE_RATE_CDF: tuple[float, ...] = (
    0.00000, 0.00000, 0.00000, 0.00000, 0.00000, 0.00000, 0.00000, 0.00000, 0.00000, 0.00000,
    0.00000, 0.00003, 0.00019, 0.00051, 0.00101, 0.00157, 0.00245, 0.00360, 0.00515, 0.00716,
    0.00958, 0.01253, 0.01603, 0.02027, 0.02511, 0.03090, 0.03765, 0.04527, 0.05395, 0.06380,
    0.07488, 0.08725, 0.10101, 0.11619, 0.13240, 0.15039, 0.16958, 0.18994, 0.21171, 0.23492,
    0.25893, 0.28436, 0.31056, 0.33761, 0.36574, 0.39438, 0.42340, 0.45297, 0.48270, 0.51258,
    0.54266, 0.57230, 0.60158, 0.63001, 0.65840, 0.68535, 0.71163, 0.73695, 0.76099, 0.78415,
    0.80563, 0.82609, 0.84517, 0.86294, 0.87943, 0.89479, 0.90856, 0.92114, 0.93231, 0.94262,
    0.95138, 0.95935, 0.96638, 0.97229, 0.97741, 0.98177, 0.98536, 0.98859, 0.99108, 0.99323,
    0.99507, 0.99638, 0.99746, 0.99824, 0.99881, 0.99927, 0.99968, 0.99989, 0.99999, 1.00000,
    1.00000, 1.00000, 1.00000, 1.00000, 1.00000, 1.00000, 1.00000, 1.00000, 1.00000, 1.00000,
    1.00000,
)

STRATEGY_WIDTH = 1 / 3          # 밴드 폭 (R 대비) — ±3% 공고에서 1%p
STRATEGY_STEP = 1 / 24          # 후보 밴드 이동 간격
SAMPLE_STEPS = 16               # 밴드 안 균등 베팅 근사 점 개수
LARGE_FIELD_BIDDERS = 500       # 참여자 수 구간 경계 (리포트용)
MAX_JUDGE_MISMATCH = 0.05       # 하한가 판정 불일치 허용 비율
MAX_MEDIAN_OFFSET = 0.025       # 경쟁자 베팅 사정율 중앙값 허용 범위 (|s-1|)
COMPETING_REMARKS = frozenset({"정상", "낙찰하한선 미달"})
NORMAL_REMARK = "정상"


@dataclass(frozen=True)
class Band:
    """R 대비 비율로 표현한 밴드 (low ≤ target ≤ high)."""
    low: float
    high: float
    target: float


DEFAULT_BAND = Band(low=-7 / 12, high=-1 / 4, target=-5 / 12)   # ±3% → 98.25~99.25%, 목표 98.75%
CENTER_BAND = Band(low=-1 / 6, high=1 / 6, target=0.0)          # 비교용: 사정율 100% 부근


@dataclass(frozen=True)
class RawBid:
    """개찰 완료 공고 하나의 원자료."""
    basis: float                # 기초금액 B
    planned: float              # 예정가격 P
    a_value: float              # A값
    lower_rate: float           # 낙찰하한율 r (소수, 예: 0.89745)
    range_pct: float            # 예비가격 범위 R (%)
    bidders: tuple[tuple[float, str, str], ...]  # (투찰액, 비고, 사업자번호)


@dataclass(frozen=True)
class SampleBid:
    """분석용 공고: 경쟁자 베팅 위치(u, 정렬됨)."""
    comp_u: tuple[float, ...]

    @property
    def fair(self) -> float:
        """공정몫 — 무작위로 찍었을 때의 낙찰확률 1/N."""
        return 1 / (len(self.comp_u) + 1)

    @property
    def n_bidders(self) -> int:
        return len(self.comp_u) + 1


@dataclass(frozen=True)
class BandDecision:
    band: Band                       # 이번 판단 후 적용할 밴드
    applied: bool                    # 밴드를 새로 교체했는지
    sample_bids: int
    active_edge: Optional[float]     # 적용 밴드의 낙찰확률 (공정몫 대비 배수)
    best: Optional[Band]
    best_edge: Optional[float]
    center_edge: Optional[float]
    segments: dict = field(default_factory=dict)


def reserve_rate_cdf(u: float) -> float:
    """사정율이 u 이하일 확률 (u 는 R 대비 비율). 격자 사이 선형보간."""
    if u <= -1.0:
        return 0.0
    if u >= 1.0:
        return 1.0
    pos = (u + 1.0) / _CDF_STEP
    i = int(pos)
    frac = pos - i
    lo = RESERVE_RATE_CDF[i]
    hi = RESERVE_RATE_CDF[min(i + 1, len(RESERVE_RATE_CDF) - 1)]
    return lo + (hi - lo) * frac


def bet_to_u(amount: float, *, basis: float, a_value: float, lower_rate: float, range_pct: float) -> float:
    """투찰액 → 그 금액이 낙찰하한가가 되는 사정율 (R 대비 비율)."""
    s = ((amount - a_value) / lower_rate + a_value) / basis
    return (s - 1.0) * 100.0 / range_pct


def win_probability(comp_u_sorted: Sequence[float], u_bet: float) -> float:
    """u_bet 에 베팅했을 때 낙찰확률 = F(u_bet) - F(바로 아래 경쟁자)."""
    i = bisect.bisect_left(comp_u_sorted, u_bet)
    below = comp_u_sorted[i - 1] if i > 0 else -1.0
    return max(0.0, reserve_rate_cdf(u_bet) - reserve_rate_cdf(below))


def _judgement_mismatch(raw: RawBid) -> float:
    lb = (raw.planned - raw.a_value) * raw.lower_rate + raw.a_value
    judged = [(amt, rmrk) for amt, rmrk, _ in raw.bidders if rmrk in COMPETING_REMARKS]
    if not judged:
        return 1.0
    bad = sum(1 for amt, rmrk in judged if (amt >= lb) != (rmrk == NORMAL_REMARK))
    return bad / len(judged)


def to_sample_bid(raw: RawBid, exclude_biz: Iterable[str]) -> Optional[SampleBid]:
    """원자료 → 분석용 공고. 모델이 맞지 않는 공고(수기심사 등)는 None."""
    if raw.basis <= 0 or raw.planned <= 0 or raw.lower_rate <= 0 or raw.range_pct <= 0:
        return None
    if _judgement_mismatch(raw) > MAX_JUDGE_MISMATCH:
        return None
    excluded = set(exclude_biz)
    def to_u(amount: float) -> float:
        return bet_to_u(amount, basis=raw.basis, a_value=raw.a_value,
                        lower_rate=raw.lower_rate, range_pct=raw.range_pct)

    all_u = [to_u(amt) for amt, rmrk, _ in raw.bidders if rmrk in COMPETING_REMARKS]
    if not all_u:
        return None
    median_offset = abs(statistics.median(all_u) * raw.range_pct / 100.0)
    if median_offset > MAX_MEDIAN_OFFSET:
        return None
    comp = sorted(to_u(amt) for amt, rmrk, biz in raw.bidders
                  if rmrk in COMPETING_REMARKS and biz not in excluded)
    return SampleBid(comp_u=tuple(comp))


def _band_win_probability(bid: SampleBid, band: Band) -> float:
    width = band.high - band.low
    points = (band.low + width * (k + 0.5) / SAMPLE_STEPS for k in range(SAMPLE_STEPS))
    return statistics.fmean(win_probability(bid.comp_u, u) for u in points)


def window_edge(bids: Sequence[SampleBid], band: Band) -> Optional[float]:
    """밴드 안에 고르게 투찰했을 때 기대 낙찰 ÷ 공정몫. 1.0 = 무작위와 같음."""
    fair = sum(b.fair for b in bids)
    if not bids or fair <= 0:
        return None
    return sum(_band_win_probability(b, band) for b in bids) / fair


def candidate_bands() -> list[Band]:
    starts = int(round((2.0 - STRATEGY_WIDTH) / STRATEGY_STEP))
    bands = []
    for k in range(starts + 1):
        low = -1.0 + STRATEGY_STEP * k
        high = low + STRATEGY_WIDTH
        bands.append(Band(low=low, high=high, target=(low + high) / 2))
    return bands


def _segments(bids: Sequence[SampleBid], current: Band) -> dict:
    lower = Band(low=current.low - STRATEGY_STEP * 3, high=current.high - STRATEGY_STEP * 3,
                 target=current.target - STRATEGY_STEP * 3)
    groups = {
        "n_lt_500": [b for b in bids if b.n_bidders < LARGE_FIELD_BIDDERS],
        "n_ge_500": [b for b in bids if b.n_bidders >= LARGE_FIELD_BIDDERS],
    }
    return {
        name: {
            "bids": len(group),
            "current_edge": window_edge(group, current),
            "lower_band_edge": window_edge(group, lower),
            "center_edge": window_edge(group, CENTER_BAND),
        }
        for name, group in groups.items()
    }


def decide_band(
    bids: Sequence[SampleBid],
    current: Band,
    *,
    min_sample: int = 200,
    margin: float = 1.15,
) -> BandDecision:
    """월간 재계산: 표본이 충분하고 새 밴드가 현재보다 margin 배 이상 좋을 때만 교체.

    매달 최고 구간으로 갈아끼우면 표본이 적은 달의 우연한 빈틈을 쫓아 성과가 떨어진다
    (2026 워크포워드: 무조건 교체 x1.05 vs 고정 x1.27). 그래서 교체 문턱을 둔다.
    """
    current_edge = window_edge(bids, current)
    center_edge = window_edge(bids, CENTER_BAND)
    segments = _segments(bids, current)
    if len(bids) < min_sample or current_edge is None:
        return BandDecision(band=current, applied=False, sample_bids=len(bids),
                            active_edge=current_edge, best=None, best_edge=None,
                            center_edge=center_edge, segments=segments)

    scored = [(window_edge(bids, band), band) for band in candidate_bands()]
    best_edge, best = max(scored, key=lambda pair: pair[0])
    if best_edge > 0 and best != current and best_edge >= current_edge * margin:
        return BandDecision(band=best, applied=True, sample_bids=len(bids),
                            active_edge=best_edge, best=best, best_edge=best_edge,
                            center_edge=center_edge, segments=_segments(bids, best))
    return BandDecision(band=current, applied=False, sample_bids=len(bids),
                        active_edge=current_edge, best=best, best_edge=best_edge,
                        center_edge=center_edge, segments=segments)
