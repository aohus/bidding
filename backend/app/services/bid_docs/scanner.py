"""공고 1건의 입찰공고문을 찾아 내려받고 텍스트를 추출한다.

결과 상태:
  ok          텍스트 추출 성공
  no_doc      공고문 첨부가 없음
  unsupported 내려받았지만 추출 불가 (암호화/배포용/스캔본/손상/크기 초과)
  failed      일시 오류 (API/다운로드) → 재시도 대상
"""
import logging
from dataclasses import dataclass
from typing import Iterable, Literal, Optional

import httpx

from app.models.bid import BidNotice
from app.schemas.bid import BidAttachment
from app.services.bid_attachments import legacy_attachments, map_ntce_attachments
from app.services.bid_docs.downloader import DownloadError, download_document
from app.services.bid_docs.isolated import extract_text_isolated
from app.services.bid_docs.text_extract import UnsupportedDocument, compact
from app.services.narajangter import narajangter_service

logger = logging.getLogger(__name__)

DocStatus = Literal["ok", "no_doc", "unsupported", "failed"]

SUPPORTED_EXTENSIONS = {"hwp", "hwpx", "pdf"}
MAX_CANDIDATES = 3
ORIGINAL_DIV = "공고서"
NOTICE_NAME_HINT = "공고문"
LEGACY_STD_DIV = "표준공고문서"


@dataclass(frozen=True)
class DocScanResult:
    status: DocStatus
    text_compact: Optional[str] = None
    source_file_nm: Optional[str] = None
    error: Optional[str] = None


def infer_bid_type(data: dict) -> str:
    """공사 공고만 주공종명·공사현장지역명을 가진다 (frontend lib/bidType.ts 와 동일 규칙)."""
    return "cnstwk" if data.get("mainCnsttyNm") or data.get("cnstrtsiteRgnNm") else "servc"


def _extension(name: str) -> Optional[str]:
    return name.rsplit(".", 1)[-1].lower() if "." in name else None


def _extractable(att: BidAttachment) -> bool:
    ext = _extension(att.fileNm)
    return ext is None or ext in SUPPORTED_EXTENSIONS


def select_notice_documents(attachments: Iterable[BidAttachment]) -> list[BidAttachment]:
    """입찰공고문 후보 (우선순위 순): 공고서 원본 → 공고서(변환본) → 파일명 '공고문' → 표준공고문서."""
    atts = [a for a in attachments if _extractable(a)]
    tiers = [
        [a for a in atts if (a.docDivNm or "") == ORIGINAL_DIV],
        [a for a in atts if (a.docDivNm or "").startswith(ORIGINAL_DIV)],
        [a for a in atts if NOTICE_NAME_HINT in a.fileNm],
        [a for a in atts if (a.docDivNm or "") == LEGACY_STD_DIV],
    ]
    picked: list[BidAttachment] = []
    for tier in tiers:
        for att in tier:
            if att not in picked:
                picked.append(att)
    return picked[:MAX_CANDIDATES]


async def _list_attachments(notice: BidNotice) -> list[BidAttachment]:
    data = notice.data or {}
    items = await narajangter_service.get_attachments_by_bid(
        notice.bid_ntce_no, notice.bid_ntce_ord, infer_bid_type(data)
    )
    return map_ntce_attachments(items) or legacy_attachments(data)


async def scan_notice_document(client: httpx.AsyncClient, notice: BidNotice) -> DocScanResult:
    try:
        candidates = select_notice_documents(await _list_attachments(notice))
    except Exception as exc:
        logger.warning("attachment lookup failed for %s: %s", notice.bid_ntce_no, type(exc).__name__)
        return DocScanResult("failed", error="attachment lookup failed")
    if not candidates:
        return DocScanResult("no_doc")

    transient = False
    for att in candidates:
        try:
            data = await download_document(client, att.fileUrl)
            text = await extract_text_isolated(data)
            return DocScanResult("ok", text_compact=compact(text), source_file_nm=att.fileNm)
        except UnsupportedDocument as exc:
            logger.info("unsupported notice document %s (%s): %s", notice.bid_ntce_no, att.fileNm, exc)
        except (DownloadError, httpx.HTTPError) as exc:
            transient = True
            logger.info("notice document download failed %s (%s): %s", notice.bid_ntce_no, att.fileNm, type(exc).__name__)
    if transient:
        return DocScanResult("failed", error="download failed")
    return DocScanResult("unsupported", error="no extractable document")
