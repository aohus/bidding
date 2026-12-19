"""면허제한 행 → 그룹 구조 변환 (검색결과 '허용업종' 표시용)."""
from app.services.license_groups import (
    HeldLicense,
    build_license_groups,
    license_name,
    normalize_mfrc_term,
    parse_held_licenses,
    parse_mfrc,
)


def _row(no="B1", ord_="000", grp="1", sno="1", lcns="조경공사업/0005", permsn=None, mfrc=None):
    return (no, ord_, grp, sno, lcns, permsn, mfrc)


class TestLicenseName:
    def test_strips_code_suffix(self):
        assert license_name("조경식재ㆍ시설물공사업/4993", None) == "조경식재ㆍ시설물공사업"

    def test_keeps_name_without_slash(self):
        assert license_name("나무병원(1종)", None) == "나무병원(1종)"

    def test_falls_back_to_permission_list(self):
        assert license_name("", "토목공사업") == "토목공사업"

    def test_empty_returns_none(self):
        assert license_name(None, "") is None


class TestParseMfrc:
    def test_single_field(self):
        assert parse_mfrc("[1^조경식재공사]") == ["조경식재공사"]

    def test_multi_field_drops_numbers(self):
        assert parse_mfrc("[1^조경식재공사^조경시설물설치공사]") == ["조경식재공사", "조경시설물설치공사"]

    def test_empty(self):
        assert parse_mfrc(None) == [] and parse_mfrc("") == [] and parse_mfrc("[]") == []


class TestBuildLicenseGroups:
    def test_groups_or_and_structure(self):
        """R26BK01910775: ① 조경공사업  ② 조경식재ㆍ시설물공사업 + 상ㆍ하수도설비공사업."""
        rows = [
            _row(grp="2", sno="2", lcns="상ㆍ하수도설비공사업/4996"),
            _row(grp="1", sno="1", lcns="조경공사업/0005"),
            _row(grp="2", sno="1", lcns="조경식재ㆍ시설물공사업/4993"),
        ]

        groups = build_license_groups(rows)[("B1", "000")]

        assert [g.grpNo for g in groups] == ["1", "2"]
        assert [lic.nm for lic in groups[0].lcnss] == ["조경공사업"]
        assert [lic.nm for lic in groups[1].lcnss] == ["조경식재ㆍ시설물공사업", "상ㆍ하수도설비공사업"]

    def test_group_numbers_sort_numerically(self):
        rows = [_row(grp="10", lcns="A/1"), _row(grp="2", lcns="B/2")]

        assert [g.grpNo for g in build_license_groups(rows)[("B1", "000")]] == ["2", "10"]

    def test_keeps_main_fields_per_license(self):
        rows = [_row(lcns="조경식재ㆍ시설물공사업/4993", mfrc="[1^조경식재공사]")]

        lic = build_license_groups(rows)[("B1", "000")][0].lcnss[0]

        assert lic.mfrcFlds == ["조경식재공사"]

    def test_separates_notice_orders(self):
        rows = [_row(ord_="000", lcns="A/1"), _row(ord_="001", lcns="B/2")]

        result = build_license_groups(rows)

        assert [lic.nm for lic in result[("B1", "000")][0].lcnss] == ["A"]
        assert [lic.nm for lic in result[("B1", "001")][0].lcnss] == ["B"]

    def test_skips_rows_without_name_and_dedups(self):
        rows = [_row(sno="1", lcns="A/1"), _row(sno="2", lcns="A/1"), _row(sno="3", lcns=None, permsn=None)]

        groups = build_license_groups(rows)[("B1", "000")]

        assert [lic.nm for lic in groups[0].lcnss] == ["A"]


class TestNormalizeMainField:
    def test_drops_trailing_eop(self):
        assert normalize_mfrc_term("조경식재공사업") == "조경식재공사"

    def test_keeps_data_form(self):
        assert normalize_mfrc_term(" 조경식재공사 ") == "조경식재공사"


class TestParseHeldLicenses:
    def test_inline_main_field(self):
        assert parse_held_licenses(["조경식재ㆍ시설물공사업(조경식재공사업)"]) == [
            HeldLicense("조경식재ㆍ시설물공사업", ("조경식재공사",)),
        ]

    def test_multiple_inline_main_fields(self):
        assert parse_held_licenses(["조경식재ㆍ시설물공사업(조경식재공사/조경시설물설치공사)"]) == [
            HeldLicense("조경식재ㆍ시설물공사업", ("조경식재공사", "조경시설물설치공사")),
        ]

    def test_middle_dot_belongs_to_main_field_name(self):
        assert parse_held_licenses(["실내건축공사업(금속구조물·창호·온실공사)"]) == [
            HeldLicense("실내건축공사업", ("금속구조물·창호·온실공사",)),
        ]

    def test_parenthesized_license_names_stay_literal(self):
        names = ["나무병원(1종)", "산림조합(지역조합)", "산림사업법인(산림토목)", "전문국가유산수리업(조경업)"]

        assert parse_held_licenses(names) == [HeldLicense(n, None) for n in names]

    def test_main_field_box_applies_to_licenses_without_inline(self):
        result = parse_held_licenses(["나무병원", "조경식재ㆍ시설물공사업(조경식재공사)"], ["포장공사업"])

        assert result == [
            HeldLicense("나무병원", ("포장공사",)),
            HeldLicense("조경식재ㆍ시설물공사업", ("조경식재공사",)),
        ]

    def test_no_main_field_means_any(self):
        assert parse_held_licenses(["토목공사업"]) == [HeldLicense("토목공사업", None)]


class TestParseMfrcMultiEntry:
    def test_bracket_list_format(self):
        """실데이터: 주력 둘 이상은 '[1^토공사],[2^포장공사]' 형태."""
        assert parse_mfrc("[1^토공사],[2^포장공사]") == ["토공사", "포장공사"]

    def test_middle_dot_names_survive(self):
        assert parse_mfrc("[1^금속구조물·창호·온실공사]") == ["금속구조물·창호·온실공사"]
