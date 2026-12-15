"""입찰공고문 텍스트 추출 (HWPX / HWP5 / PDF) — 합성 픽스처."""
import io
import struct
import zipfile
import zlib

import pytest

from app.services.bid_docs import text_extract as te
from app.services.bid_docs.text_extract import (
    DocumentTooLarge,
    UnsupportedDocument,
    compact,
    detect_kind,
    extract_text,
)


# ---------------------------------------------------------------- helpers
def make_hwpx(sections: dict[str, str], mimetype=b"application/hwp+zip") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", mimetype)
        for name, xml in sections.items():
            zf.writestr(name, xml)
    return buf.getvalue()


def para(*runs: str) -> str:
    inner = "".join(f'<hp:run charPrIDRef="0"><hp:t>{r}</hp:t></hp:run>' for r in runs)
    return f'<hp:p id="0">{inner}</hp:p>'


def section(*paras: str) -> str:
    return '<?xml version="1.0"?><hs:sec xmlns:hp="x" xmlns:hs="y">' + "".join(paras) + "</hs:sec>"


def hwp_record(tag: int, payload: bytes, level: int = 0) -> bytes:
    size = len(payload)
    if size >= 0xFFF:
        return struct.pack("<II", tag | (level << 10) | (0xFFF << 20), size) + payload
    return struct.pack("<I", tag | (level << 10) | (size << 20)) + payload


def wchars(text: str) -> bytes:
    return text.encode("utf-16-le")


def make_pdf(text: str) -> bytes:
    """ASCII 텍스트 한 줄짜리 최소 PDF (xref 오프셋 계산)."""
    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return out.getvalue()


# ---------------------------------------------------------------- detect / compact
def test_detect_kind():
    assert detect_kind(make_hwpx({"Contents/section0.xml": section()})) == "hwpx"
    assert detect_kind(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 10) == "hwp"
    assert detect_kind(b"%PDF-1.7 ...") == "pdf"
    assert detect_kind(b"AC1032\0\0") is None
    # 일반 zip(xlsx 등)은 hwpx 가 아니다
    assert detect_kind(make_hwpx({"xl/workbook.xml": "<x/>"}, mimetype=b"application/vnd.openxml")) is None


def test_compact_removes_all_whitespace():
    assert compact(" 사전 \n조사\t 및  실태조사 ") == "사전조사및실태조사"


# ---------------------------------------------------------------- HWPX
def test_hwpx_joins_runs_and_sections_in_order():
    data = make_hwpx({
        "Contents/section1.xml": section(para("둘째 섹션")),
        "Contents/section0.xml": section(para("사전", "조사 &amp; 실태"), para("다음 문단")),
    })

    text = extract_text(data)

    assert text.index("사전조사 & 실태") < text.index("다음 문단") < text.index("둘째 섹션")
    assert "<hp:" not in text


def test_hwpx_nested_tags_inside_t_are_stripped():
    data = make_hwpx({"Contents/section0.xml": section(
        '<hp:p><hp:run><hp:t>실태<hp:tab/>조사</hp:t></hp:run></hp:p>'
    )})
    assert compact(extract_text(data)) == "실태조사"


def test_hwpx_without_sections_is_unsupported():
    with pytest.raises(UnsupportedDocument):
        extract_text(make_hwpx({"Contents/header.xml": "<x/>"}))


def test_hwpx_zip_bomb_guard(monkeypatch):
    monkeypatch.setattr(te, "MAX_DECOMPRESSED_BYTES", 100)
    data = make_hwpx({"Contents/section0.xml": section(para("가" * 200))})
    with pytest.raises(DocumentTooLarge):
        extract_text(data)


# ---------------------------------------------------------------- HWP5 records
def test_hwp_para_text_records_skip_controls():
    ext_ctrl = struct.pack("<H", 11) + b"\0" * 14  # 확장 컨트롤 = 8 wchar
    tab = struct.pack("<H", 9) + b"\0" * 14  # 탭(인라인) = 8 wchar
    payload = wchars("사전") + ext_ctrl + wchars("조사") + tab + wchars("끝") + struct.pack("<H", 13)
    stream = hwp_record(66, b"\0" * 22) + hwp_record(te.HWPTAG_PARA_TEXT, payload, level=1)

    assert te.parse_hwp_records(stream) == "사전조사\t끝\n"


def test_hwp_extended_size_record():
    big = wchars("가" * 3000)  # 6000 bytes > 0xFFF → 확장 크기 필드
    assert te.parse_hwp_records(hwp_record(te.HWPTAG_PARA_TEXT, big)) == "가" * 3000


def test_hwp_truncated_record_stops_cleanly():
    stream = hwp_record(te.HWPTAG_PARA_TEXT, wchars("정상")) + struct.pack("<I", 67 | (50 << 20)) + b"\0\0"
    assert te.parse_hwp_records(stream) == "정상"


def test_hwp_section_decompression_and_guard(monkeypatch):
    raw = hwp_record(te.HWPTAG_PARA_TEXT, wchars("실태조사"))
    deflated = zlib.compressobj(wbits=-15)
    compressed = deflated.compress(raw) + deflated.flush()

    assert te.hwp_section_text(compressed, compressed=True, budget=10_000) == "실태조사"
    assert te.hwp_section_text(raw, compressed=False, budget=10_000) == "실태조사"
    with pytest.raises(DocumentTooLarge):
        te.hwp_section_text(compressed, compressed=True, budget=4)


def test_hwp_header_flags():
    header = b"HWP Document File" + b"\0" * 15 + struct.pack("<I", 0x05000000) + struct.pack("<I", 0b11)
    assert te.parse_hwp_header(header) == (True, True)
    with pytest.raises(UnsupportedDocument):
        te.parse_hwp_header(b"not a hwp header")


def test_hwp_invalid_ole_is_unsupported():
    with pytest.raises(UnsupportedDocument):
        extract_text(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 100)


# ---------------------------------------------------------------- PDF
def test_pdf_text():
    assert "SAJEON JOSA" in extract_text(make_pdf("SAJEON JOSA"))


def test_broken_pdf_is_unsupported():
    with pytest.raises(UnsupportedDocument):
        extract_text(b"%PDF-1.4\n garbage")


# ---------------------------------------------------------------- misc
def test_unknown_format_is_unsupported():
    with pytest.raises(UnsupportedDocument):
        extract_text(b"AC1032\0\0 dwg")


def test_text_is_capped(monkeypatch):
    monkeypatch.setattr(te, "MAX_TEXT_CHARS", 5)
    data = make_hwpx({"Contents/section0.xml": section(para("가나다라마바사"))})
    assert len(extract_text(data)) == 5


# ---------------------------------------------------------------- 보안: 병적 입력
@pytest.mark.parametrize("payload", ["<hp:t>" * 50_000, "<" * 300_000, "<hp:t" * 50_000])
def test_hwpx_tokenizer_is_linear_on_pathological_input(payload):
    import time

    start = time.monotonic()
    te._hwpx_section_text(payload)
    assert time.monotonic() - start < 1.0


def test_hwpx_tokenizer_ignores_similar_tags():
    xml = '<hp:p><hp:run><hp:tab/><hp:t>본문</hp:t><hp:tbl><hp:t/></hp:tbl></hp:run></hp:p>'
    assert te._hwpx_section_text(xml) == "본문\n"


def test_hwpx_section_size_cap(monkeypatch):
    monkeypatch.setattr(te, "MAX_SECTION_BYTES", 50)
    data = make_hwpx({"Contents/section0.xml": section(para("가" * 100))})
    with pytest.raises(DocumentTooLarge):
        extract_text(data)


def test_hwp_records_stop_at_text_cap():
    stream = b"".join(hwp_record(te.HWPTAG_PARA_TEXT, wchars("가" * 100)) for _ in range(10))
    assert len(te.parse_hwp_records(stream, max_chars=150)) <= 200


def test_hwp_budget_is_cumulative_across_sections():
    raw = hwp_record(66, b"\0" * 1000)  # 텍스트 없는 레코드만 있는 섹션
    deflated = zlib.compressobj(wbits=-15)
    compressed = deflated.compress(raw) + deflated.flush()
    sections = [compressed] * 5

    with pytest.raises(DocumentTooLarge):
        te.hwp_sections_text(sections, compressed=True, budget=3000)
    assert te.hwp_sections_text(sections, compressed=True, budget=10_000).strip() == ""


def test_hwp_section_count_cap(monkeypatch):
    monkeypatch.setattr(te, "MAX_HWP_SECTIONS", 2)
    with pytest.raises(DocumentTooLarge):
        te.hwp_sections_text([b"", b"", b""], compressed=False, budget=10_000)
