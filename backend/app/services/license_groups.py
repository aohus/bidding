"""면허제한(bid_license_limits) 행 해석.

나라장터 면허제한은 면허 하나가 한 행이고 lmt_grp_no 로 묶인다.
그룹끼리는 OR(하나만 충족하면 됨), 같은 그룹 안의 면허끼리는 AND(모두 필요).

예) R26BK01910775
    1-1 조경공사업/0005
    2-1 조경식재ㆍ시설물공사업/4993
    2-2 상ㆍ하수도설비공사업/4996
  → ① 조경공사업  또는  ② 조경식재ㆍ시설물공사업 + 상ㆍ하수도설비공사업
"""
import re
from typing import AbstractSet, Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

from app.schemas.bid import LicenseGroupInfo, LicenseLimitInfo

# (bid_ntce_no, bid_ntce_ord, lmt_grp_no, lmt_sno, lcns_lmt_nm, permsn_indstryty_list, indstryty_mfrc_fld_list)
LicenseRow = Tuple[str, str, Optional[str], Optional[str], Optional[str], Optional[str], Optional[str]]
NoticeKey = Tuple[str, str]


# '업종(주력)' 표기: 괄호 안 항목이 모두 '…공사' 또는 '…공사업' 일 때만 주력으로 본다.
# 업종명 자체에 괄호가 흔하다: 나무병원(1종), 산림조합(지역조합), 전문국가유산수리업(조경업).
_INLINE_MFRC = re.compile(r"^(?P<name>.+?)\s*\((?P<inner>[^()]+)\)\s*$")
# 여러 주력은 '/' 로 구분. '·' 는 주력명 자체에 쓰인다 (금속구조물·창호·온실공사).
_MFRC_SEP = "/"


class HeldLicense(NamedTuple):
    """보유 업종 하나.

    mfrc 가 None 이면 주력분야 무관(어떤 주력의 공고든 참가 가능).
    exact 는 업종 목록에 있는 실제 등록기준 명 — 정확히 일치로 비교한다 (아니면 부분일치).
    """
    name: str
    mfrc: Optional[Tuple[str, ...]]
    exact: bool = False


def normalize_mfrc_term(term: str) -> str:
    """'조경식재공사업' → '조경식재공사'. 데이터의 주력분야명은 '…공사' 형태다."""
    term = term.strip()
    return term[:-1] if term.endswith("공사업") else term


def _inline_mfrc(term: str) -> Optional[Tuple[str, Tuple[str, ...]]]:
    m = _INLINE_MFRC.match(term)
    if not m:
        return None
    parts = [p.strip() for p in m.group("inner").split(_MFRC_SEP) if p.strip()]
    if not parts or not all(p.endswith(("공사", "공사업")) for p in parts):
        return None
    return m.group("name").strip(), tuple(normalize_mfrc_term(p) for p in parts)


def parse_held_licenses(
    terms: Sequence[str],
    box_mfrc: Sequence[str] = (),
    known_names: AbstractSet[str] = frozenset(),
) -> List[HeldLicense]:
    """업종명 입력값 → 보유 업종 목록.

    '업종(주력)' 으로 적은 주력은 그 업종에만, 주력분야 칸(box_mfrc)은 괄호 주력이 없는 업종에 적용.
    known_names(업종 목록)에 있는 이름은 exact. 업종명 자체에 괄호가 있으면(나무병원(1종)) 그대로 이름.
    """
    box = tuple(normalize_mfrc_term(t) for t in box_mfrc if t.strip()) or None
    held = []
    for term in terms:
        term = term.strip()
        inline = None if term in known_names else _inline_mfrc(term)
        name, mfrc = inline if inline else (term, box)
        held.append(HeldLicense(name, mfrc, name in known_names))
    return held


def license_name(lcns_lmt_nm: Optional[str], permsn_indstryty_list: Optional[str]) -> Optional[str]:
    """'조경식재ㆍ시설물공사업/4993' → '조경식재ㆍ시설물공사업'. 면허명이 없으면 허용업종목록."""
    if lcns_lmt_nm:
        return lcns_lmt_nm.rsplit("/", 1)[0] if "/" in lcns_lmt_nm else lcns_lmt_nm
    return permsn_indstryty_list or None


_BRACKETED = re.compile(r"\[([^\[\]]*)\]")


def parse_mfrc(raw: Optional[str]) -> List[str]:
    """주력분야 목록 → 이름들.

    '[1^조경식재공사]' → ['조경식재공사'], '[1^토공사],[2^포장공사]' → ['토공사', '포장공사'],
    '[1^토공사^포장공사]' → ['토공사', '포장공사'].
    """
    text = (raw or "").strip()
    segments = _BRACKETED.findall(text) or [text]
    return [f.strip() for seg in segments for f in seg.split("^") if f.strip() and not f.strip().isdigit()]


def permission_names(raw: Optional[str]) -> List[str]:
    """허용업종목록 '[조경식재ㆍ시설물공사업/4993],[나무병원(1종)/4161]' → 업종명들."""
    return [n for n in (license_name(seg.strip(), None) for seg in _BRACKETED.findall(raw or "")) if n]


def _num(value: Optional[str]) -> Tuple[int, str]:
    text = str(value or "")
    return (int(text), text) if text.isdigit() else (10**9, text)


def build_license_groups(rows: Iterable[LicenseRow]) -> Dict[NoticeKey, List[LicenseGroupInfo]]:
    """공고(번호, 차수)별 면허제한 그룹. 그룹·면허 순서는 번호 숫자순, 같은 그룹 안 중복 면허는 하나로."""
    grouped: Dict[NoticeKey, Dict[str, List[Tuple[Tuple[int, str], LicenseLimitInfo]]]] = {}
    for no, ord_, grp, sno, lcns, permsn, mfrc in rows:
        name = license_name(lcns, permsn)
        if not name:
            continue
        lic = LicenseLimitInfo(nm=name, mfrcFlds=parse_mfrc(mfrc))
        grouped.setdefault((no, ord_), {}).setdefault(str(grp or ""), []).append((_num(sno), lic))

    result: Dict[NoticeKey, List[LicenseGroupInfo]] = {}
    for key, groups in grouped.items():
        infos = []
        for grp_no in sorted(groups, key=_num):
            seen, lcnss = set(), []
            for _, lic in sorted(groups[grp_no], key=lambda t: t[0]):
                ident = (lic.nm, tuple(lic.mfrcFlds))
                if ident not in seen:
                    seen.add(ident)
                    lcnss.append(lic)
            infos.append(LicenseGroupInfo(grpNo=grp_no, lcnss=lcnss))
        result[key] = infos
    return result
