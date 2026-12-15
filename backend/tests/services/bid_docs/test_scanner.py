"""공고문 스캐너 — 첨부 선택, 다운로드→추출 결과 상태 결정 (외부 호출 mock)."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.schemas.bid import BidAttachment
from app.services.bid_docs import scanner as mod
from app.services.bid_docs.downloader import DownloadError
from app.services.bid_docs.scanner import infer_bid_type, scan_notice_document, select_notice_documents
from app.services.bid_docs.text_extract import UnsupportedDocument


def att(div, name, url=None, source="ntce"):
    return BidAttachment(source=source, docDivNm=div, fileNm=name,
                         fileUrl=url or f"https://www.g2b.go.kr/{name}")


def test_infer_bid_type():
    assert infer_bid_type({"mainCnsttyNm": "조경식재공사"}) == "cnstwk"
    assert infer_bid_type({"cnstrtsiteRgnNm": "경기도"}) == "cnstwk"
    assert infer_bid_type({}) == "servc"


def test_select_prefers_original_then_converted_then_name():
    atts = [
        att("내역서", "내역서.xlsx"),
        att("공고서(변환본)", "공고문.pdf"),
        att("기타문서", "시방서.hwp"),
        att("공고서", "공고문.hwpx"),
        att("기타문서", "입찰공고문_재공고.hwp"),
        att("공고서", "공고문_도면.dwg"),
    ]
    picked = [a.fileNm for a in select_notice_documents(atts)]
    assert picked == ["공고문.hwpx", "공고문.pdf", "입찰공고문_재공고.hwp"]


def test_select_falls_back_to_legacy_standard_doc():
    atts = [att("표준공고문서", "표준공고문서", source="legacy"), att("기타문서", "시방서.hwp")]
    assert [a.docDivNm for a in select_notice_documents(atts)] == ["표준공고문서"]


def test_select_nothing():
    assert select_notice_documents([att("내역서", "내역서.xlsx")]) == []


NOTICE = MagicMock(bid_ntce_no="R1", bid_ntce_ord="000", data={"mainCnsttyNm": "조경식재공사"})


@pytest.fixture
def api():
    with patch.object(mod.narajangter_service, "get_attachments_by_bid", AsyncMock()) as m:
        yield m


@pytest.mark.asyncio
class TestScanNoticeDocument:
    async def test_ok_uses_first_extractable_candidate(self, api):
        api.return_value = []
        with patch.object(mod, "map_ntce_attachments", return_value=[
                att("공고서", "공고문.hwpx"), att("공고서(변환본)", "공고문.pdf")]), \
             patch.object(mod, "download_document", AsyncMock(side_effect=[b"bad", b"good"])), \
             patch.object(mod, "extract_text_isolated", AsyncMock(side_effect=[UnsupportedDocument("x"), "사전 조사 실시"])):
            result = await scan_notice_document(MagicMock(), NOTICE)

        assert result.status == "ok"
        assert result.text_compact == "사전조사실시"
        assert result.source_file_nm == "공고문.pdf"
        assert api.await_args.args[2] == "cnstwk"

    async def test_no_doc_when_nothing_selectable(self, api):
        api.return_value = []
        with patch.object(mod, "map_ntce_attachments", return_value=[att("내역서", "a.xlsx")]):
            result = await scan_notice_document(MagicMock(), NOTICE)
        assert result.status == "no_doc"

    async def test_falls_back_to_legacy_urls_when_api_empty(self, api):
        api.return_value = []
        notice = MagicMock(bid_ntce_no="R2", bid_ntce_ord="000",
                           data={"stdNtceDocUrl": "https://www.g2b.go.kr/std"})
        with patch.object(mod, "map_ntce_attachments", return_value=[]), \
             patch.object(mod, "download_document", AsyncMock(return_value=b"x")) as dl, \
             patch.object(mod, "extract_text_isolated", AsyncMock(return_value="본문")):
            result = await scan_notice_document(MagicMock(), notice)
        assert result.status == "ok"
        assert dl.await_args.args[1] == "https://www.g2b.go.kr/std"

    async def test_unsupported_when_all_candidates_unextractable(self, api):
        api.return_value = []
        with patch.object(mod, "map_ntce_attachments", return_value=[att("공고서", "공고문.hwp")]), \
             patch.object(mod, "download_document", AsyncMock(return_value=b"x")), \
             patch.object(mod, "extract_text_isolated", AsyncMock(side_effect=UnsupportedDocument("enc"))):
            result = await scan_notice_document(MagicMock(), NOTICE)
        assert result.status == "unsupported"

    async def test_failed_on_transient_errors(self, api):
        api.side_effect = RuntimeError("api down")
        with patch.object(mod, "map_ntce_attachments", return_value=[]):
            assert (await scan_notice_document(MagicMock(), NOTICE)).status == "failed"

        api.side_effect = None
        api.return_value = []
        with patch.object(mod, "map_ntce_attachments", return_value=[att("공고서", "공고문.hwpx")]), \
             patch.object(mod, "download_document", AsyncMock(side_effect=DownloadError("timeout"))):
            assert (await scan_notice_document(MagicMock(), NOTICE)).status == "failed"
