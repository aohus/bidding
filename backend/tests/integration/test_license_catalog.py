"""업종 목록(등록기준 업종명 + 업종별 주력분야) — 실제 PostgreSQL."""
import pytest

from app.models.bid import BidLicenseLimit, BidSubsiCnstty
from app.services import license_catalog

pytestmark = pytest.mark.asyncio

LANDSCAPE = "조경식재ㆍ시설물공사업"


async def _lic(db, no, lcns, mfrc=None, sno="1"):
    db.add(BidLicenseLimit(bid_ntce_no=no, bid_ntce_ord="000", lmt_grp_no="1", lmt_sno=sno,
                           lcns_lmt_nm=lcns, indstryty_mfrc_fld_list=mfrc))
    await db.flush()


class TestLicenseCatalog:
    async def test_names_codes_main_fields_and_counts(self, db):
        await _lic(db, "A", f"{LANDSCAPE}/4993", "[1^조경식재공사]")
        await _lic(db, "B", f"{LANDSCAPE}/4993", "[1^조경시설물설치공사]")
        await _lic(db, "C", f"{LANDSCAPE}/4993")
        await _lic(db, "D", "지반조성ㆍ포장공사업/4989", "[1^토공사],[2^포장공사]")
        await _lic(db, "E", "나무병원(1종)/4161")

        catalog = await license_catalog.load_catalog(db)

        by_name = {e.nm: e for e in catalog.entries}
        assert by_name[LANDSCAPE].code == "4993"
        assert by_name[LANDSCAPE].mfrcFlds == ["조경시설물설치공사", "조경식재공사"]
        assert by_name[LANDSCAPE].cnt == 3
        assert by_name["지반조성ㆍ포장공사업"].mfrcFlds == ["토공사", "포장공사"]
        assert by_name["나무병원(1종)"].mfrcFlds == []
        assert catalog.entries[0].nm == LANDSCAPE  # 많이 쓰인 순
        assert "나무병원(1종)" in catalog.names

    async def test_subsi_names_are_included(self, db):
        db.add(BidSubsiCnstty(bid_ntce_no="S", bid_ntce_ord="000", sno=1, subsi_cnstty_nm="철강구조물공사업"))
        await db.flush()

        catalog = await license_catalog.load_catalog(db)

        assert "철강구조물공사업" in catalog.names

    async def test_get_catalog_caches(self, db):
        await _lic(db, "A", f"{LANDSCAPE}/4993")
        first = await license_catalog.get_catalog(db)
        await _lic(db, "B", "토목공사업/0001")

        second = await license_catalog.get_catalog(db)

        assert second is first
        assert "토목공사업" not in second.names
