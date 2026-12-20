"""월간 추천 사정율 밴드 재계산 — 실제 PostgreSQL.

다른 테스트 데이터와 섞이지 않도록 기준 시각을 2031-01 로, 표본 공고를 2030 하반기로 둔다.
"""
from datetime import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models.bid import BidBasisAmount, BidOpeningResult, BidReservePrice, BidStrategyBand
from app.services.bid_strategy_math import DEFAULT_BAND
from app.services.bid_strategy_service import KST, get_active_band_row, run_monthly_band_update

pytestmark = pytest.mark.asyncio

NOW = datetime(2031, 1, 15, 5, 0, tzinfo=KST)
B, A, RATE = 1_000_000_000, 23_000_000, 0.87745


def amount_at(s: float) -> int:
    """사정율 s 의 낙찰하한가 (= s 에 베팅한 투찰액)."""
    return round((B * s - A) * RATE + A)


def basis_data(no: str) -> dict:
    return {"bidNtceNo": no, "bssamt": str(B), "sftyMngcst": str(A),
            "rsrvtnPrceRngBgnRate": "-3", "rsrvtnPrceRngEndRate": "+3"}


async def add_bid(db, make_notice, no: str, *, bets: list[float], planned_rate=0.99,
                  with_reserve=True, my_biz=None):
    await make_notice(no, openg_dt="203010011100", data={"sucsfbidLwltRate": "87.745"})
    db.add(BidBasisAmount(bid_ntce_no=no, bid_ntce_ord="000", bid_type="cnstwk", data=basis_data(no)))
    planned = B * planned_rate
    lb = (planned - A) * RATE + A
    opening = [
        {"bidprcAmt": str(amount_at(s)), "rmrk": "정상" if amount_at(s) >= lb else "낙찰하한선 미달",
         "prcbdrBizno": f"9{i:09d}"}
        for i, s in enumerate(bets)
    ]
    if my_biz:
        opening.append({"bidprcAmt": str(amount_at(0.9999)), "rmrk": "정상", "prcbdrBizno": my_biz})
    db.add(BidOpeningResult(bid_ntce_no=no, bid_ntce_ord="000", data=opening))
    if with_reserve:
        db.add(BidReservePrice(bid_ntce_no=no, bid_ntce_ord="000", bid_type="cnstwk",
                               bssamt=B, plnprc=int(planned)))
    await db.flush()


def crowded_center() -> list[float]:
    return [0.997 + 0.006 * i / 59 for i in range(60)]


async def no_fetch(*_args):
    raise AssertionError("예정가격이 모두 있으면 API 를 부르면 안 된다")


async def test_표본이_부족하면_기본_밴드를_유지하고_결과를_기록한다(db, make_notice):
    for k in range(3):
        await add_bid(db, make_notice, f"STRAT-A{k}", bets=crowded_center())

    row = await run_monthly_band_update(db, now=NOW, min_sample=100, fetcher=no_fetch)

    assert row.sample_bids == 3
    assert row.applied is False
    assert (row.low_ratio, row.high_ratio, row.target_ratio) == (
        DEFAULT_BAND.low, DEFAULT_BAND.high, DEFAULT_BAND.target)
    assert row.active_edge is not None and row.center_edge is not None
    assert row.window_from == "203007010000"
    assert set(row.report["segments"]) == {"n_lt_500", "n_ge_500"}


async def test_모델_밖_공고와_에러_캐시는_표본에서_빠진다(db, make_notice):
    await add_bid(db, make_notice, "STRAT-B0", bets=crowded_center())
    # 수기심사형: 전원이 사정율 +9% 자리에 투찰
    await add_bid(db, make_notice, "STRAT-B1", bets=[1.09] * 30)
    await make_notice("STRAT-B2", openg_dt="203010011100")
    await db.execute(pg_insert(BidOpeningResult).values(bid_ntce_no="STRAT-B2", bid_ntce_ord="000", data=None))

    row = await run_monthly_band_update(db, now=NOW, min_sample=100, fetcher=no_fetch)

    assert row.sample_bids == 1


async def test_빠진_예정가격은_API로_보강한_뒤_표본에_넣는다(db, make_notice):
    await add_bid(db, make_notice, "STRAT-C0", bets=crowded_center(), with_reserve=False)
    calls = []

    async def fake_fetch(no, ord_, hint_type, openg_dt):
        calls.append((no, hint_type, openg_dt))
        return {"bssamt": str(B), "plnprc": str(int(B * 0.99)), "rlOpengDt": "2030-10-01 11:00"}, "cnstwk", 1

    row = await run_monthly_band_update(db, now=NOW, min_sample=100, fetcher=fake_fetch)

    assert calls == [("STRAT-C0", "cnstwk", "203010011100")]
    assert row.report["reserve_fetch"]["saved"] == 1
    assert row.sample_bids == 1
    saved = (await db.execute(select(BidReservePrice).where(BidReservePrice.bid_ntce_no == "STRAT-C0"))).scalar_one()
    assert saved.plnprc == int(B * 0.99)


async def test_앱_사용자의_투찰은_경쟁자에서_뺀다(db, make_notice, make_user):
    await make_user(business_number="123-45-67890")
    await add_bid(db, make_notice, "STRAT-D0", bets=crowded_center(), my_biz="1234567890")

    row = await run_monthly_band_update(db, now=NOW, min_sample=100, fetcher=no_fetch)

    # 경쟁자 60명 → 공정몫 1/61 (사용자 포함 시 62명)
    assert row.report["segments"]["n_lt_500"]["bids"] == 1
    assert row.sample_bids == 1


async def test_가장_최근_계산이_현재_밴드(db, make_notice):
    for k in range(3):
        await add_bid(db, make_notice, f"STRAT-E{k}", bets=crowded_center())
    first = await run_monthly_band_update(db, now=NOW, min_sample=100, fetcher=no_fetch)
    second = await run_monthly_band_update(db, now=NOW, min_sample=1, margin=1.0, fetcher=no_fetch)

    active = await get_active_band_row(db)

    assert active.id == second.id != first.id
    assert second.applied is True
    rows = (await db.execute(select(BidStrategyBand).where(BidStrategyBand.window_to == "203101150500"))).scalars().all()
    assert len(rows) == 2


# --- 예정가격 보강 (리뷰 반영) ---------------------------------------------------
from app.services.bid_strategy_service import fill_missing_reserve_prices  # noqa: E402
from app.services.narajangter import RateLimitError  # noqa: E402

WINDOW = ("203007010000", "203101140500")


async def test_보강은_표본이_될_수_있는_공고만_대상으로(db, make_notice):
    await add_bid(db, make_notice, "STRAT-F0", bets=crowded_center(), with_reserve=False)
    # 기초금액 없음 → 표본이 될 수 없으니 API 를 쓰지 않는다
    await make_notice("STRAT-F1", openg_dt="203010011100", data={"sucsfbidLwltRate": "87.745"})
    db.add(BidOpeningResult(bid_ntce_no="STRAT-F1", bid_ntce_ord="000", data=[{"bidprcAmt": "1", "rmrk": "정상"}]))
    # 개찰결과가 빈 배열 → 대상 아님
    await add_bid(db, make_notice, "STRAT-F2", bets=[], with_reserve=False)
    await db.flush()
    seen = []

    async def fetch(no, *_):
        seen.append(no)
        return None, "cnstwk", 1

    stats = await fill_missing_reserve_prices(db, *WINDOW, max_calls=10, fetcher=fetch)

    assert seen == ["STRAT-F0"]
    assert stats["saved"] == 0  # 빈 응답은 저장하지 않는다


async def test_보강_한도는_실제_호출_수로_센다(db, make_notice):
    for k in range(4):
        await add_bid(db, make_notice, f"STRAT-G{k}", bets=crowded_center(), with_reserve=False)

    async def fetch_two_calls(*_):
        return None, "servc", 2   # 공사·용역 둘 다 시도

    stats = await fill_missing_reserve_prices(db, *WINDOW, max_calls=3, fetcher=fetch_two_calls)

    assert stats["calls"] == 4  # 2건 처리 후 한도(3) 도달
    assert stats["pending"] == 3


async def test_한도초과면_멈추고_다른_오류는_건너뛴다(db, make_notice):
    for k in range(3):
        await add_bid(db, make_notice, f"STRAT-H{k}", bets=crowded_center(), with_reserve=False)
    outcomes = [RuntimeError("timeout"), RateLimitError("429"), AssertionError("호출되면 안 됨")]

    async def flaky(*_):
        raise outcomes.pop(0)

    stats = await fill_missing_reserve_prices(db, *WINDOW, max_calls=10, fetcher=flaky)

    assert stats["errors"] == 1
    assert stats["rate_limited"] is True
    assert len(outcomes) == 1
