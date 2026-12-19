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

    async def test_upjong_or_subsi(self, db, make_notice):
        """직접 참가 가능한 공고 + 부공종에 이 업종이 있는 공고를 모두 보여준다."""
        for no in ("BOTH", "UPJONG_ONLY", "SUBSI_ONLY", "NEITHER"):
            await make_notice(no, rgst_dt="202612151000")
        await _license(db, "BOTH", "건축공사업")
        await _subsi(db, "BOTH", LANDSCAPE)
        await _license(db, "UPJONG_ONLY", "건축공사업")
        await _license(db, "SUBSI_ONLY", "토목공사업")
        await _subsi(db, "SUBSI_ONLY", LANDSCAPE)
        await _license(db, "NEITHER", "토목공사업")
        await _subsi(db, "NEITHER", "철강구조물공사업")

        result = await _search(db, _params(indstrytyNm="건축공사업", subsiCnsttyNm=LANDSCAPE))

        assert result == ["BOTH", "SUBSI_ONLY", "UPJONG_ONLY"]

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


class TestHeldLicenseMatch:
    """업종 필터 = 보유 업종으로 참가 가능한 공고.

    면허제한 그룹(lmt_grp_no)끼리는 OR, 같은 그룹 안 면허끼리는 AND.
    그룹 하나의 모든 면허를 보유 업종으로 채우고, 각 면허의 주력분야가 비었거나
    보유 주력에 포함되면 참가 가능. 보유 주력은 '업종(주력)' 표기 또는 주력분야 칸.
    """

    HELD = "나무병원,조경식재ㆍ시설물공사업(조경식재공사업)"
    SHOWN = ["LAND", "LAND_PLANT", "LAND_PLANT_TREE", "LAND_TREE", "OR_LAND", "TREE"]

    async def _cases(self, db, make_notice):
        for no in ("LAND", "LAND_PLANT", "TREE", "LAND_TREE", "LAND_PLANT_TREE",
                   "LAND_FAC", "OR_AND_SEWER", "OR_LAND", "CIVIL"):
            await make_notice(no, rgst_dt="202612151000")
        await _license(db, "LAND", LANDSCAPE)
        await _license(db, "LAND_PLANT", LANDSCAPE, "[1^조경식재공사]")
        await _license(db, "TREE", "나무병원(1종)")
        await _license(db, "LAND_TREE", LANDSCAPE, sno="1")
        await _license(db, "LAND_TREE", "나무병원(1종)", sno="2")
        await _license(db, "LAND_PLANT_TREE", LANDSCAPE, "[1^조경식재공사]", sno="1")
        await _license(db, "LAND_PLANT_TREE", "나무병원(1종)", sno="2")
        await _license(db, "LAND_FAC", LANDSCAPE, "[1^조경시설물설치공사]")
        # 조경공사업 or (조경식재공사업 and 상하수도) → 안 보임
        await _license(db, "OR_AND_SEWER", "조경공사업", grp="1")
        await _license(db, "OR_AND_SEWER", LANDSCAPE, "[1^조경식재공사]", grp="2", sno="1")
        await _license(db, "OR_AND_SEWER", "상ㆍ하수도설비공사업", grp="2", sno="2")
        # 조경공사업 or 조경식재공사업 → 보임
        await _license(db, "OR_LAND", "조경공사업", grp="1")
        await _license(db, "OR_LAND", LANDSCAPE, "[1^조경식재공사]", grp="2")
        await _license(db, "CIVIL", "토목공사업")

    async def test_inline_main_field_notation(self, db, make_notice):
        await self._cases(db, make_notice)

        assert await _search(db, _params(indstrytyNm=self.HELD)) == self.SHOWN

    async def test_main_field_box_gives_same_result(self, db, make_notice):
        await self._cases(db, make_notice)

        result = await _search(db, _params(
            indstrytyNm="나무병원,조경식재ㆍ시설물공사업", mfrcFldNm="조경식재공사업"))

        assert result == self.SHOWN

    async def test_without_main_field_any_main_field_is_ok(self, db, make_notice):
        await self._cases(db, make_notice)

        result = await _search(db, _params(indstrytyNm="나무병원,조경식재ㆍ시설물공사업"))

        assert result == sorted(self.SHOWN + ["LAND_FAC"])

    async def test_single_license_cannot_fill_and_group(self, db, make_notice):
        await self._cases(db, make_notice)

        assert await _search(db, _params(indstrytyNm=LANDSCAPE)) == ["LAND", "LAND_FAC", "LAND_PLANT", "OR_LAND"]

    async def test_parenthesized_license_name_is_not_main_field(self, db, make_notice):
        """'나무병원(1종)' 의 괄호는 업종명 일부 — 주력으로 해석하지 않는다."""
        await self._cases(db, make_notice)

        assert await _search(db, _params(indstrytyNm="나무병원(1종)")) == ["TREE"]

    async def test_inline_main_field_binds_to_its_license_only(self, db, make_notice):
        """괄호 주력은 그 업종에만 적용 — 주력을 안 적은 다른 보유 업종은 주력 무관."""
        for no in ("ROAD_PAVE", "LAND_FAC"):
            await make_notice(no, rgst_dt="202612151000")
        await _license(db, "ROAD_PAVE", "지반조성ㆍ포장공사업", "[1^포장공사]")
        await _license(db, "LAND_FAC", LANDSCAPE, "[1^조경시설물설치공사]")

        result = await _search(db, _params(indstrytyNm=f"{LANDSCAPE}(조경식재공사),지반조성ㆍ포장공사업"))

        assert result == ["ROAD_PAVE"]

    async def test_notice_without_license_info_is_excluded(self, db, make_notice):
        await make_notice("NOLIC", rgst_dt="202612151000")

        assert await _search(db, _params(indstrytyNm=LANDSCAPE)) == []

    async def test_groups_of_other_notice_order_are_not_mixed(self, db, make_notice):
        await make_notice("ORD", ord_="001", rgst_dt="202612151000")
        db.add(BidLicenseLimit(bid_ntce_no="ORD", bid_ntce_ord="000", lmt_grp_no="1", lmt_sno="1",
                               lcns_lmt_nm=f"{LANDSCAPE}/4993"))
        db.add(BidLicenseLimit(bid_ntce_no="ORD", bid_ntce_ord="001", lmt_grp_no="1", lmt_sno="1",
                               lcns_lmt_nm="토목공사업/0001"))
        await db.flush()

        assert await _search(db, _params(indstrytyNm=LANDSCAPE)) == []

    async def test_main_field_alone_accepts_trailing_eop(self, db, make_notice):
        """업종 없이 주력분야만: '조경식재공사업' 도 데이터의 '조경식재공사' 에 매칭."""
        await make_notice("PLANT", rgst_dt="202612151000")
        await _license(db, "PLANT", LANDSCAPE, "[1^조경식재공사]")

        assert await _search(db, _params(mfrcFldNm="조경식재공사업")) == ["PLANT"]


class TestLicenseGroupsInResults:
    """검색결과 BidItem.lcnsLmtGrps 에 그룹 구조가 실린다 (허용업종 표시용)."""

    async def test_enrich_returns_groups(self, db, make_notice):
        notice = await make_notice("GRP", rgst_dt="202612151000")
        await _license(db, "GRP", LANDSCAPE, "[1^조경식재공사]", grp="2", sno="1")
        await _license(db, "GRP", "상ㆍ하수도설비공사업", grp="2", sno="2")
        await _license(db, "GRP", "조경공사업", grp="1", sno="1")

        [item] = await bid_data_service.enrich_notices(db, [notice])

        groups = [[(lic.nm, lic.mfrcFlds) for lic in g.lcnss] for g in item.lcnsLmtGrps]
        assert groups == [
            [("조경공사업", [])],
            [(LANDSCAPE, ["조경식재공사"]), ("상ㆍ하수도설비공사업", [])],
        ]
        # 사정율 통계 그룹 키로 쓰이는 기존 직렬화는 그대로
        assert item.permsnIndstrytyListNms == f"상ㆍ하수도설비공사업, 조경공사업, {LANDSCAPE}"

    async def test_no_license_rows_gives_empty_list(self, db, make_notice):
        notice = await make_notice("NOLIC", rgst_dt="202612151000")

        [item] = await bid_data_service.enrich_notices(db, [notice])

        assert item.lcnsLmtGrps == []


class TestExactLicenseName:
    """목록(실제 등록기준 업종명)에 있는 이름은 정확히 일치로 비교한다. 목록에 없는 값은 부분일치."""

    async def test_catalog_name_does_not_match_longer_names(self, db, make_notice):
        for no in ("ELEC", "OVERSEAS"):
            await make_notice(no, rgst_dt="202612151000")
        db.add(BidLicenseLimit(bid_ntce_no="ELEC", bid_ntce_ord="000", lmt_grp_no="1", lmt_sno="1",
                               lcns_lmt_nm="전기공사업/0036"))
        db.add(BidLicenseLimit(bid_ntce_no="OVERSEAS", bid_ntce_ord="000", lmt_grp_no="1", lmt_sno="1",
                               lcns_lmt_nm="해외건설업(전기공사업)/9031"))
        await db.flush()

        assert await _search(db, _params(indstrytyNm="전기공사업")) == ["ELEC"]

    async def test_permission_list_entry_matches_exactly(self, db, make_notice):
        await make_notice("PERM", rgst_dt="202612151000")
        db.add(BidLicenseLimit(bid_ntce_no="PERM", bid_ntce_ord="000", lmt_grp_no="1", lmt_sno="1",
                               lcns_lmt_nm="토목공사업/0001",
                               permsn_indstryty_list=f"[{LANDSCAPE}/4993],[나무병원(1종)/4161]"))
        await db.flush()

        assert await _search(db, _params(indstrytyNm="나무병원(1종)")) == ["PERM"]

    async def test_legacy_partial_term_still_matches(self, db, make_notice):
        """예전에 직접 입력해 저장한 '조경식재' 같은 값은 목록에 없으므로 부분일치."""
        await make_notice("LAND", rgst_dt="202612151000")
        await _license(db, "LAND", LANDSCAPE)

        assert await _search(db, _params(indstrytyNm="조경식재")) == ["LAND"]

    async def test_subsi_catalog_name_is_exact(self, db, make_notice):
        for no in ("S_STEEL", "S_STEEL_PLUS"):
            await make_notice(no, rgst_dt="202612151000")
        await _subsi(db, "S_STEEL", "철강구조물공사업")
        await _subsi(db, "S_STEEL_PLUS", "해외건설업(철강구조물공사업)")

        assert await _search(db, _params(subsiCnsttyNm="철강구조물공사업")) == ["S_STEEL"]


class TestReviewEdgeCases:
    async def test_main_field_only_with_subsi_is_or(self, db, make_notice):
        """업종 없이 주력분야 + 부공종: (주력 조건) OR (부공종) — 부공종 OR 의미와 일치."""
        for no in ("PLANT", "FAC_WITH_SUBSI", "FAC"):
            await make_notice(no, rgst_dt="202612151000")
        await _license(db, "PLANT", LANDSCAPE, "[1^조경식재공사]")
        await _license(db, "FAC_WITH_SUBSI", LANDSCAPE, "[1^조경시설물설치공사]")
        await _subsi(db, "FAC_WITH_SUBSI", "철강구조물공사업")
        await _license(db, "FAC", LANDSCAPE, "[1^조경시설물설치공사]")

        result = await _search(db, _params(mfrcFldNm="조경식재공사", subsiCnsttyNm="철강구조물공사업"))

        assert result == ["FAC_WITH_SUBSI", "PLANT"]

    async def test_nameless_row_does_not_block_group(self, db, make_notice):
        """업종명이 빈 면허 행은 판정에서 무시한다 (표시에서도 빠지는 행)."""
        await make_notice("NAMELESS", rgst_dt="202612151000")
        await _license(db, "NAMELESS", LANDSCAPE, sno="1")
        db.add(BidLicenseLimit(bid_ntce_no="NAMELESS", bid_ntce_ord="000", lmt_grp_no="1", lmt_sno="2",
                               lcns_lmt_nm=None, permsn_indstryty_list=None))
        await db.flush()

        assert await _search(db, _params(indstrytyNm=LANDSCAPE)) == ["NAMELESS"]

    async def test_group_of_only_nameless_rows_is_not_vacuously_satisfied(self, db, make_notice):
        await make_notice("ONLY_NAMELESS", rgst_dt="202612151000")
        db.add(BidLicenseLimit(bid_ntce_no="ONLY_NAMELESS", bid_ntce_ord="000", lmt_grp_no="1", lmt_sno="1",
                               lcns_lmt_nm="", permsn_indstryty_list=None))
        await db.flush()

        assert await _search(db, _params(indstrytyNm=LANDSCAPE)) == []

    async def test_catalog_load_failure_falls_back_to_partial_match(self, db, make_notice, monkeypatch):
        from app.services import license_catalog

        async def boom(_db):
            raise RuntimeError("db down")

        monkeypatch.setattr(license_catalog, "load_catalog", boom)
        await make_notice("LAND", rgst_dt="202612151000")
        await _license(db, "LAND", LANDSCAPE)

        assert await _search(db, _params(indstrytyNm="조경식재")) == ["LAND"]
