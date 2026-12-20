"""추천 사정율 밴드 계산 (순수 함수) 테스트."""
import pytest

from app.services.bid_strategy_math import (
    CENTER_BAND,
    DEFAULT_BAND,
    Band,
    RawBid,
    SampleBid,
    bet_to_u,
    decide_band,
    reserve_rate_cdf,
    to_sample_bid,
    win_probability,
    window_edge,
)

B, A, RATE, RANGE = 1_000_000_000, 23_000_000, 0.87745, 3.0


def lower_bound(s: float) -> float:
    return (B * s - A) * RATE + A


def make_raw(plnprc_rate: float, bids: list[tuple[float, str, str]]) -> RawBid:
    return RawBid(basis=B, planned=B * plnprc_rate, a_value=A, lower_rate=RATE,
                  range_pct=RANGE, bidders=tuple(bids))


class TestReserveRateCdf:
    def test_범위_양끝은_0과_1(self):
        assert reserve_rate_cdf(-1.0) == 0.0
        assert reserve_rate_cdf(1.0) == 1.0
        assert reserve_rate_cdf(-5.0) == 0.0
        assert reserve_rate_cdf(5.0) == 1.0

    def test_단조증가이고_중앙은_절반_근처(self):
        values = [reserve_rate_cdf(u / 100) for u in range(-100, 101)]
        assert all(a <= b for a, b in zip(values, values[1:]))
        assert 0.5 < reserve_rate_cdf(0.0) < 0.6

    def test_격자_사이는_선형보간(self):
        mid = reserve_rate_cdf(-0.33)
        assert reserve_rate_cdf(-0.34) <= mid <= reserve_rate_cdf(-0.32)


class TestBetToU:
    def test_낙찰하한가가_되는_사정율을_범위_대비_비율로(self):
        # 사정율 98.75% 의 낙찰하한가에 투찰 → u = -1.25% / 3% = -0.41667
        u = bet_to_u(lower_bound(0.9875), basis=B, a_value=A, lower_rate=RATE, range_pct=RANGE)
        assert u == pytest.approx(-0.41667, abs=1e-5)

    def test_사정율_100퍼센트는_0(self):
        u = bet_to_u(lower_bound(1.0), basis=B, a_value=A, lower_rate=RATE, range_pct=RANGE)
        assert u == pytest.approx(0.0, abs=1e-9)


class TestWinProbability:
    def test_아래에_경쟁자가_없으면_사정율이_베팅_이하일_확률(self):
        assert win_probability((), -0.2) == pytest.approx(reserve_rate_cdf(-0.2))

    def test_바로_아래_경쟁자까지의_확률질량(self):
        p = win_probability((-0.5, -0.3, 0.1), -0.2)
        assert p == pytest.approx(reserve_rate_cdf(-0.2) - reserve_rate_cdf(-0.3))

    def test_같은_자리_경쟁자는_아래로_보지_않는다(self):
        p = win_probability((-0.2,), -0.2)
        assert p == pytest.approx(reserve_rate_cdf(-0.2))


class TestToSampleBid:
    def test_등록된_사업자의_투찰은_경쟁자에서_뺀다(self):
        raw = make_raw(0.99, [
            (lower_bound(0.995), "정상", "111"),
            (lower_bound(0.98), "낙찰하한선 미달", "222"),
            (lower_bound(1.01), "정상", "MINE"),
        ])
        sample = to_sample_bid(raw, exclude_biz={"MINE"})

        assert sample is not None
        assert len(sample.comp_u) == 2
        assert list(sample.comp_u) == sorted(sample.comp_u)
        assert sample.fair == pytest.approx(1 / 3)

    def test_예가초과_취소_등은_경쟁자가_아니다(self):
        raw = make_raw(0.99, [
            (lower_bound(0.995), "정상", "111"),
            (lower_bound(0.995), "예가초과", "333"),
            (lower_bound(0.995), "전자입찰취소신청", "444"),
        ])
        sample = to_sample_bid(raw, exclude_biz=set())
        assert sample is not None and len(sample.comp_u) == 1

    def test_하한가_판정이_개찰결과와_어긋나면_모델_밖_공고로_제외(self):
        # 실제 하한(99%) 위인데 '미달' 판정 → 공고 하한율과 실제 기준이 다른 공고
        raw = make_raw(0.99, [(lower_bound(0.995), "낙찰하한선 미달", str(i)) for i in range(10)])
        assert to_sample_bid(raw, exclude_biz=set()) is None

    def test_경쟁자가_사정율_범위_밖에_몰려있으면_제외(self):
        # 수기심사 공고처럼 전원이 사정율 +9% 자리에 투찰
        raw = make_raw(0.99, [(lower_bound(1.09), "정상", str(i)) for i in range(10)])
        assert to_sample_bid(raw, exclude_biz=set()) is None

    def test_필수값이_없으면_제외(self):
        raw = RawBid(basis=0, planned=B, a_value=A, lower_rate=RATE, range_pct=RANGE,
                     bidders=((1.0, "정상", "1"),))
        assert to_sample_bid(raw, exclude_biz=set()) is None


def crowded_center_bid() -> SampleBid:
    """경쟁자가 중앙(u -0.15~+0.15)에 촘촘하고 왼쪽 어깨는 비어 있는 공고."""
    comp = tuple(sorted(-0.15 + 0.3 * i / 199 for i in range(200)))
    return SampleBid(comp_u=comp)


class TestWindowEdge:
    def test_경쟁자가_빈_구간이_몰린_구간보다_낙찰확률이_높다(self):
        bids = [crowded_center_bid()] * 3
        assert window_edge(bids, DEFAULT_BAND) > window_edge(bids, CENTER_BAND)

    def test_표본이_없으면_None(self):
        assert window_edge([], DEFAULT_BAND) is None


class TestDecideBand:
    def test_표본이_부족하면_현재_밴드_유지(self):
        decision = decide_band([crowded_center_bid()] * 10, current=CENTER_BAND, min_sample=200)

        assert decision.applied is False
        assert decision.band == CENTER_BAND
        assert decision.sample_bids == 10
        assert decision.active_edge is not None

    def test_새_밴드가_여유있게_이기면_교체(self):
        decision = decide_band([crowded_center_bid()] * 5, current=CENTER_BAND,
                               min_sample=5, margin=1.15)

        assert decision.applied is True
        assert decision.band != CENTER_BAND
        assert decision.band.low <= decision.band.target <= decision.band.high
        assert decision.active_edge == pytest.approx(decision.best_edge)

    def test_차이가_여유폭보다_작으면_교체하지_않는다(self):
        decision = decide_band([crowded_center_bid()] * 5, current=DEFAULT_BAND,
                               min_sample=5, margin=100.0)

        assert decision.applied is False
        assert decision.band == DEFAULT_BAND

    def test_참여자수_구간별_성과를_리포트에_남긴다(self):
        small = crowded_center_bid()
        decision = decide_band([small] * 5, current=DEFAULT_BAND, min_sample=5)

        assert set(decision.segments) == {"n_lt_500", "n_ge_500"}
        assert decision.segments["n_lt_500"]["bids"] == 5
        assert decision.segments["n_ge_500"]["bids"] == 0

    def test_밴드_값은_범위_대비_비율(self):
        assert DEFAULT_BAND == Band(low=-7 / 12, high=-1 / 4, target=-5 / 12)


class TestDecideBandEdgeCases:
    def test_이미_최적_밴드면_교체로_기록하지_않는다(self):
        bids = [crowded_center_bid()] * 5
        best = decide_band(bids, current=CENTER_BAND, min_sample=1).best

        decision = decide_band(bids, current=best, min_sample=1, margin=1.0)

        assert decision.applied is False
        assert decision.band == best
