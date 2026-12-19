"""업종 목록: 면허제한·부공종 데이터에 실제로 나온 등록기준 업종명과 업종별 주력분야.

검색 폼 자동완성과, 업종 필터의 정확 일치 판단(목록에 있는 이름 = 정확히 일치)에 쓴다.
전체 테이블 집계라 프로세스 메모리에 CACHE_TTL 동안 캐시한다.
"""
import asyncio
import logging
import time
from collections import defaultdict
from typing import Dict, List, NamedTuple, Optional, Set

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bid import BidLicenseLimit, BidSubsiCnstty
from app.schemas.bid import LicenseCatalogEntry
from app.services.license_groups import license_name, parse_mfrc, permission_names

CACHE_TTL_SECONDS = 6 * 60 * 60
# 집계 실패 시 빈 목록(= 모든 업종 부분일치)으로 이 시간만큼 버틴다 — 매 요청 재시도로 DB 를 두드리지 않게.
FAILURE_TTL_SECONDS = 60
EMPTY_CATALOG_NAMES: frozenset = frozenset()

logger = logging.getLogger(__name__)


class LicenseCatalog(NamedTuple):
    entries: List[LicenseCatalogEntry]  # 많이 쓰인 순
    names: frozenset


_cache: Optional[LicenseCatalog] = None
_loaded_at = 0.0
_ttl = CACHE_TTL_SECONDS
_lock = asyncio.Lock()


def _is_fresh() -> bool:
    return _cache is not None and time.monotonic() - _loaded_at < _ttl


def _code_of(lcns_lmt_nm: Optional[str]) -> Optional[str]:
    if lcns_lmt_nm and "/" in lcns_lmt_nm:
        return lcns_lmt_nm.rsplit("/", 1)[1].strip() or None
    return None


async def load_catalog(db: AsyncSession) -> LicenseCatalog:
    """DB 에서 업종 목록을 새로 집계한다."""
    lic_rows = (await db.execute(
        select(
            BidLicenseLimit.lcns_lmt_nm,
            BidLicenseLimit.permsn_indstryty_list,
            BidLicenseLimit.indstryty_mfrc_fld_list,
            func.count(),
        ).group_by(
            BidLicenseLimit.lcns_lmt_nm,
            BidLicenseLimit.permsn_indstryty_list,
            BidLicenseLimit.indstryty_mfrc_fld_list,
        )
    )).all()
    subsi_rows = (await db.execute(
        select(BidSubsiCnstty.subsi_cnstty_nm, func.count()).group_by(BidSubsiCnstty.subsi_cnstty_nm)
    )).all()

    counts: Dict[str, int] = defaultdict(int)
    codes: Dict[str, str] = {}
    mfrcs: Dict[str, Set[str]] = defaultdict(set)
    for lcns, permsn, mfrc, cnt in lic_rows:
        name = license_name(lcns, None)
        if name:
            counts[name] += cnt
            mfrcs[name].update(parse_mfrc(mfrc))
            code = _code_of(lcns)
            if code:
                codes.setdefault(name, code)
        for alt in permission_names(permsn):
            counts[alt] += cnt
    for nm, cnt in subsi_rows:
        if nm and nm.strip():
            counts[nm.strip()] += cnt

    entries = [
        LicenseCatalogEntry(nm=nm, code=codes.get(nm), mfrcFlds=sorted(mfrcs.get(nm, ())), cnt=cnt)
        for nm, cnt in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    return LicenseCatalog(entries=entries, names=frozenset(counts))


async def get_catalog(db: AsyncSession) -> LicenseCatalog:
    """캐시된 업종 목록. 만료됐으면 한 번만 다시 읽는다 (동시 요청은 기다렸다 같은 결과를 쓴다).

    집계가 실패하면 빈 목록을 FAILURE_TTL_SECONDS 동안 쓴다 — 검색은 부분일치로 계속 동작한다.
    """
    global _cache, _loaded_at, _ttl
    if _is_fresh():
        return _cache
    async with _lock:
        if not _is_fresh():
            try:
                _cache, _ttl = await load_catalog(db), CACHE_TTL_SECONDS
            except Exception:
                logger.exception("업종 목록 집계 실패 — %s초 동안 빈 목록(부분일치)으로 대체", FAILURE_TTL_SECONDS)
                _cache = LicenseCatalog(entries=[], names=EMPTY_CATALOG_NAMES)
                _ttl = FAILURE_TTL_SECONDS
            _loaded_at = time.monotonic()
    return _cache


def set_catalog(catalog: LicenseCatalog) -> None:
    """캐시를 지정한 값으로 고정한다 (테스트용)."""
    global _cache, _loaded_at, _ttl
    _cache, _loaded_at, _ttl = catalog, time.monotonic(), CACHE_TTL_SECONDS


def clear_catalog() -> None:
    global _cache, _loaded_at, _ttl
    _cache, _loaded_at, _ttl = None, 0.0, CACHE_TTL_SECONDS
