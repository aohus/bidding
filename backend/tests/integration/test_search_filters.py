"""검색 필터: 주력분야 / 부공종 / 공동도급 의무지역 — 실제 PostgreSQL.

실데이터 기준 (2026-12 실측):
  - 업종명은 2022 개편으로 통합됨 (예: '조경식재ㆍ시설물공사업') → 업종만으로는 식재/시설물 구분 불가
  - 면허제한 주력분야(indstryty_mfrc_fld_list) 로 구분: '[1^조경식재공사]', '[1^조경시설물설치공사]'
  - 부공종명도 업종명 형식 ('조경식재ㆍ시설물공사업')
  - 공동도급 의무지역은 시·도 단위 ('경기도')
"""
import pytest

from app.models.bid import (
    BidJntcontrctDutyRgn,
    BidLicenseLimit,
    BidSubsiCnstty,
    UserLocation,
)
from app.schemas.bid import BidSearchParams
from app.services.bid_data_service import bid_data_service

pytestmark = pytest.mark.asyncio

LANDSCAPE = "조경식재ㆍ시설물공사업"


def _params(**kw) -> BidSearchParams:
    return BidSearchParams(inqryDiv="1", inqryBgnDt="202612010000", inqryEndDt="202612312359", **kw)


async def _search(db, params, user_id=None) -> list[str]:
    query, _ = await bid_data_service.build_filtered_query(db, params, user_id)
    rows = await db.execute(query.order_by(None))
    return sorted(n.bid_ntce_no for n in rows.scalars().all())


async def _license(db, no, name, mfrc=None, grp="1", sno="1"):
    db.add(BidLicenseLimit(bid_ntce_no=no, bid_ntce_ord="000", lmt_grp_no=grp, lmt_sno=sno,
                           lcns_lmt_nm=f"{name}/0000", indstryty_mfrc_fld_list=mfrc))
    await db.flush()


async def _subsi(db, no, name, sno=1):
    db.add(BidSubsiCnstty(bid_ntce_no=no, bid_ntce_ord="000", sno=sno, subsi_cnstty_nm=name))
    await db.flush()


async def _duty(db, no, name, sno=1):
    db.add(BidJntcontrctDutyRgn(bid_ntce_no=no, bid_ntce_ord="000", sno=sno, jntcontrct_duty_rgn_nm=name))
    await db.flush()


class TestMainFieldFilter:
    """주력분야: 해당 업종 면허 행 중 주력분야가 비었거나 입력값을 포함하는 행이 있으면 통과."""

    async def test_user_cases(self, db, make_notice):
        for no in ("ONLY_UPJONG", "SIKJAE", "SISEOLMUL", "TREE", "ROAD", "NOLIC"):
            await make_notice(no, rgst_dt="202612151000")
        await _license(db, "ONLY_UPJONG", LANDSCAPE)                      # 주력분야 미지정
        await _license(db, "SIKJAE", LANDSCAPE, "[1^조경식재공사]")
        await _license(db, "SISEOLMUL", LANDSCAPE, "[1^조경시설물설치공사]")
        await _license(db, "TREE", "나무병원(1종)")
        await _license(db, "ROAD", "지반조성ㆍ포장공사업", "[1^포장공사]")

        result = await _search(db, _params(
            indstrytyNm=f"{LANDSCAPE},나무병원", mfrcFldNm="조경식재공사"))

        assert result == ["ONLY_UPJONG", "SIKJAE", "TREE"]

    async def test_other_upjong_main_field_does_not_exclude(self, db, make_notice):
        """같은 공고의 다른 업종(토목) 주력분야 때문에 조경 공고가 빠지면 안 된다."""
        await make_notice("MIXED", rgst_dt="202612151000")
        await _license(db, "MIXED", LANDSCAPE, grp="1")
        await _license(db, "MIXED", "토목공사업", "[2^토공사^포장공사]", grp="2")

        assert await _search(db, _params(indstrytyNm=LANDSCAPE, mfrcFldNm="조경식재공사")) == ["MIXED"]

    async def test_multi_field_list_matches_any(self, db, make_notice):
        await make_notice("MULTI", rgst_dt="202612151000")
        await _license(db, "MULTI", "지반조성ㆍ포장공사업", "[1^토공사^포장공사]")

        assert await _search(db, _params(mfrcFldNm="포장공사")) == ["MULTI"]

    async def test_without_upjong_includes_notices_without_license_info(self, db, make_notice):
        await make_notice("NOLIC", rgst_dt="202612151000")
        await make_notice("SISEOLMUL", rgst_dt="202612151000")
        await _license(db, "SISEOLMUL", LANDSCAPE, "[1^조경시설물설치공사]")

        assert await _search(db, _params(mfrcFldNm="조경식재공사")) == ["NOLIC"]


class TestSubsiFilter:
    """부공종: 업종 AND 부공종."""

    async def test_upjong_and_subsi(self, db, make_notice):
        for no in ("BOTH", "UPJONG_ONLY", "SUBSI_ONLY"):
            await make_notice(no, rgst_dt="202612151000")
        await _license(db, "BOTH", "건축공사업")
        await _subsi(db, "BOTH", LANDSCAPE)
        await _license(db, "UPJONG_ONLY", "건축공사업")
        await _license(db, "SUBSI_ONLY", "토목공사업")
        await _subsi(db, "SUBSI_ONLY", LANDSCAPE)

        result = await _search(db, _params(indstrytyNm="건축공사업", subsiCnsttyNm="조경식재"))

        assert result == ["BOTH"]

    async def test_subsi_alone(self, db, make_notice):
        await make_notice("S1", rgst_dt="202612151000")
        await make_notice("S2", rgst_dt="202612151000")
        await _subsi(db, "S1", LANDSCAPE)

        assert await _search(db, _params(subsiCnsttyNm="조경")) == ["S1"]

    async def test_legacy_include_flag_no_longer_matches_upjong_terms_against_subsi(self, db, make_notice):
        """예전 '업종 검색 시 부공종 포함' 은 업종 단어로 부공종을 매칭해 엉뚱한 공고가 섞였다."""
        await make_notice("SUBSI_HIT", rgst_dt="202612151000")
        await _license(db, "SUBSI_HIT", "건축공사업")
        await _subsi(db, "SUBSI_HIT", LANDSCAPE)

        assert await _search(db, _params(indstrytyNm="조경", includeSubsiCnstty=True)) == []


class TestJntcontrctDutyRegion:
    """공동도급 의무지역 내 지역 포함만: 의무지역 없으면 통과, 있으면 내 지역 포함 시만."""

    async def test_semantics(self, db, make_user, make_notice):
        user = await make_user()
        db.add(UserLocation(user_id=user.user_id, location_name="경기도 수원시"))
        await db.flush()
        for no in ("NO_DUTY", "MINE", "OTHER", "MIXED"):
            await make_notice(no, rgst_dt="202612151000")
        await _duty(db, "MINE", "경기도")
        await _duty(db, "OTHER", "서울특별시")
        await _duty(db, "MIXED", "서울특별시", sno=1)
        await _duty(db, "MIXED", "경기도", sno=2)

        result = await _search(db, _params(jntcontrctDutyRgnOnly=True), user_id=user.user_id)

        assert result == ["MINE", "MIXED", "NO_DUTY"]
