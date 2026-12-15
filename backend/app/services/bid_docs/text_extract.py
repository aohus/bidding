"""입찰공고문 텍스트 추출 — HWPX(zip+xml) / HWP5(OLE+zlib 레코드) / PDF.

외부 파일을 다루므로 모든 경로에 크기 상한을 둔다 (zip bomb, 압축 폭탄 방지).
XML 파서를 쓰지 않고 태그를 선형 토크나이저로 훑어 <hp:t> 텍스트만 뽑는다
(엔티티 확장 공격·정규식 백트래킹 회피).
HWP5 는 공개 스펙(한글 문서 파일 형식 5.0)의 BodyText/Section* 레코드를 직접 읽는다.
신뢰할 수 없는 입력이므로 호출 측은 isolated.extract_text_isolated (별도 프로세스) 를 쓴다.
"""
import html
import io
import logging
import re
import struct
import zipfile
import zlib
from typing import Literal, Optional

logger = logging.getLogger(__name__)

DocKind = Literal["hwp", "hwpx", "pdf"]

MAX_DECOMPRESSED_BYTES = 50 * 1024 * 1024  # 문서 전체 압축 해제 상한
MAX_SECTION_BYTES = 10 * 1024 * 1024  # HWPX 섹션 하나
MAX_TEXT_CHARS = 500_000
MAX_PDF_PAGES = 60
MAX_ZIP_ENTRIES = 2_000
MAX_HWP_SECTIONS = 500

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_MAGIC = b"PK\x03\x04"
PDF_MAGIC = b"%PDF"
HWPX_MIMETYPE = b"application/hwp+zip"

HWPTAG_PARA_TEXT = 67  # HWPTAG_BEGIN(16) + 51
_HWP_SIGNATURE = b"HWP Document File"
_HWP_FLAG_COMPRESSED = 1 << 0
_HWP_FLAG_ENCRYPTED = 1 << 1
_HWP_FLAG_DISTRIBUTION = 1 << 2  # 배포용 문서: 본문이 ViewText 에 암호화돼 있다
# 1 wchar 짜리 문자 컨트롤. 나머지 0~31 은 8 wchar(16 bytes) 인라인/확장 컨트롤.
_HWP_CHAR_CONTROLS = {0, 10, 13, *range(24, 32)}
_HWP_CTRL_WCHARS = 8

_HWPX_SECTION = re.compile(r"^Contents/section(\d+)\.xml$")
# [^<>]* 는 다음 '<' 에서 멈추므로 태그가 닫히지 않은 입력에서도 전체가 선형이다.
_XML_TAG = re.compile(r"<([^<>]*)>")
_WHITESPACE = re.compile(r"\s+")


class UnsupportedDocument(Exception):
    """형식을 모르거나 손상/암호화되어 텍스트를 뽑을 수 없음."""


class DocumentTooLarge(UnsupportedDocument):
    """압축 해제 크기 상한 초과."""


def compact(text: str) -> str:
    """키워드 비교용: 모든 공백 제거 ('사전 조사' == '사전조사')."""
    return _WHITESPACE.sub("", text)


def detect_kind(data: bytes) -> Optional[DocKind]:
    if data.startswith(PDF_MAGIC):
        return "pdf"
    if data.startswith(OLE_MAGIC):
        return "hwp"
    if data.startswith(ZIP_MAGIC):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = zf.namelist()
                if "mimetype" in names and zf.read("mimetype").strip() == HWPX_MIMETYPE:
                    return "hwpx"
                if any(_HWPX_SECTION.match(n) for n in names):
                    return "hwpx"
        except zipfile.BadZipFile:
            return None
    return None


def extract_text(data: bytes) -> str:
    kind = detect_kind(data)
    if kind == "hwpx":
        text = _extract_hwpx(data)
    elif kind == "hwp":
        text = _extract_hwp(data)
    elif kind == "pdf":
        text = _extract_pdf(data)
    else:
        raise UnsupportedDocument("unknown document format")
    return text[:MAX_TEXT_CHARS]


# ---------------------------------------------------------------- HWPX
def _extract_hwpx(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise DocumentTooLarge("too many zip entries")
        sections = sorted(
            (int(m.group(1)), info)
            for info in infos
            if (m := _HWPX_SECTION.match(info.filename))
        )
        if not sections:
            raise UnsupportedDocument("hwpx without sections")
        if sum(info.file_size for _, info in sections) > MAX_DECOMPRESSED_BYTES:
            raise DocumentTooLarge("hwpx sections too large")
        parts, total = [], 0
        for _, info in sections:
            # file_size 는 헤더 값이라 위조 가능 → 실제로도 상한까지만 읽는다
            with zf.open(info) as fp:
                raw = fp.read(MAX_SECTION_BYTES + 1)
            total += len(raw)
            if len(raw) > MAX_SECTION_BYTES or total > MAX_DECOMPRESSED_BYTES:
                raise DocumentTooLarge("hwpx section too large")
            parts.append(_hwpx_section_text(raw.decode("utf-8", errors="replace")))
    return "\n".join(parts)


def _is_text_open_tag(tag: str) -> bool:
    """<hp:t> 또는 <hp:t attr=...> (자기닫힘·<hp:tab/> 등은 제외)."""
    if not tag.startswith("hp:t") or tag.endswith("/"):
        return False
    return len(tag) == 4 or tag[4].isspace()


def _hwpx_section_text(xml: str) -> str:
    out = []
    in_text = False
    pos = 0
    for match in _XML_TAG.finditer(xml):
        if in_text:
            out.append(html.unescape(xml[pos:match.start()]))
        tag = match.group(1).strip()
        if _is_text_open_tag(tag):
            in_text = True
        elif tag == "/hp:t":
            in_text = False
        elif tag == "/hp:p":
            out.append("\n")
        pos = match.end()
    return "".join(out)


# ---------------------------------------------------------------- HWP5
def parse_hwp_header(header: bytes) -> tuple[bool, bool]:
    """FileHeader 스트림 → (compressed, encrypted_or_distribution)."""
    if not header.startswith(_HWP_SIGNATURE) or len(header) < 40:
        raise UnsupportedDocument("not a hwp5 file header")
    (flags,) = struct.unpack_from("<I", header, 36)
    compressed = bool(flags & _HWP_FLAG_COMPRESSED)
    locked = bool(flags & (_HWP_FLAG_ENCRYPTED | _HWP_FLAG_DISTRIBUTION))
    return compressed, locked


def parse_hwp_records(stream: bytes, max_chars: int = MAX_TEXT_CHARS) -> str:
    """BodyText/Section 레코드 스트림에서 문단 텍스트(PARA_TEXT)만 뽑는다. max_chars 에서 중단."""
    out = []
    chars = 0
    pos, end = 0, len(stream)
    while pos + 4 <= end and chars < max_chars:
        (header,) = struct.unpack_from("<I", stream, pos)
        pos += 4
        tag, size = header & 0x3FF, (header >> 20) & 0xFFF
        if size == 0xFFF:
            if pos + 4 > end:
                break
            (size,) = struct.unpack_from("<I", stream, pos)
            pos += 4
        if pos + size > end:
            break  # 잘린 레코드
        if tag == HWPTAG_PARA_TEXT:
            text = _hwp_para_text(stream[pos:pos + size])
            out.append(text)
            chars += len(text)
        pos += size
    return "".join(out)


def _hwp_para_text(payload: bytes) -> str:
    chars = []
    n = len(payload) // 2
    i = 0
    while i < n:
        (code,) = struct.unpack_from("<H", payload, i * 2)
        if code >= 32:
            chars.append(chr(code))
            i += 1
        elif code in _HWP_CHAR_CONTROLS:
            if code in (10, 13):
                chars.append("\n")
            i += 1
        else:
            if code == 9:
                chars.append("\t")
            i += _HWP_CTRL_WCHARS
    # 서로게이트 쌍 복원 (BMP 밖 문자)
    return "".join(chars).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _inflate_section(raw: bytes, *, compressed: bool, budget: int) -> bytes:
    """섹션 스트림 압축 해제. 결과가 budget 바이트를 넘으면 DocumentTooLarge."""
    if compressed:
        inflater = zlib.decompressobj(-15)
        try:
            stream = inflater.decompress(raw, budget + 1)
        except zlib.error as exc:
            raise UnsupportedDocument("corrupt hwp section") from exc
        if len(stream) > budget or inflater.unconsumed_tail:
            raise DocumentTooLarge("hwp section too large")
    else:
        stream = raw
        if len(stream) > budget:
            raise DocumentTooLarge("hwp section too large")
    return stream


def hwp_section_text(raw: bytes, *, compressed: bool, budget: int) -> str:
    return parse_hwp_records(_inflate_section(raw, compressed=compressed, budget=budget))


def hwp_sections_text(raw_sections: list[bytes], *, compressed: bool, budget: int) -> str:
    """여러 섹션의 텍스트. 압축 해제량은 섹션 전체 누적으로 budget 을 넘을 수 없다."""
    if len(raw_sections) > MAX_HWP_SECTIONS:
        raise DocumentTooLarge("too many hwp sections")
    parts, chars = [], 0
    for raw in raw_sections:
        stream = _inflate_section(raw, compressed=compressed, budget=budget)
        budget -= len(stream)
        text = parse_hwp_records(stream, max_chars=MAX_TEXT_CHARS - chars)
        parts.append(text)
        chars += len(text)
        if chars >= MAX_TEXT_CHARS:
            break
    return "\n".join(parts)


def _extract_hwp(data: bytes) -> str:
    import olefile

    try:
        ole = olefile.OleFileIO(io.BytesIO(data))
    except (OSError, ValueError) as exc:
        raise UnsupportedDocument("invalid ole container") from exc
    with ole:
        if not ole.exists("FileHeader"):
            raise UnsupportedDocument("not a hwp5 document")
        compressed, locked = parse_hwp_header(ole.openstream("FileHeader").read())
        if locked:
            raise UnsupportedDocument("encrypted or distribution-only hwp")
        sections = sorted(
            (int(entry[1][len("Section"):]), entry)
            for entry in ole.listdir()
            if len(entry) == 2 and entry[0] == "BodyText" and entry[1].startswith("Section")
            and entry[1][len("Section"):].isdigit()
        )
        if not sections:
            raise UnsupportedDocument("hwp without body sections")
        if len(sections) > MAX_HWP_SECTIONS:
            raise DocumentTooLarge("too many hwp sections")
        raw_sections = [ole.openstream(entry).read() for _, entry in sections]
    return hwp_sections_text(raw_sections, compressed=compressed, budget=MAX_DECOMPRESSED_BYTES)


# ---------------------------------------------------------------- PDF
def _extract_pdf(data: bytes) -> str:
    from pdfminer.high_level import extract_text as pdf_extract_text
    from pdfminer.pdfparser import PDFSyntaxError

    try:
        return pdf_extract_text(io.BytesIO(data), maxpages=MAX_PDF_PAGES)
    except PDFSyntaxError as exc:
        raise UnsupportedDocument("invalid pdf") from exc
    except Exception as exc:  # pdfminer 는 손상 파일에 다양한 예외를 던진다
        logger.info("pdf extraction failed: %s", type(exc).__name__)
        raise UnsupportedDocument("pdf extraction failed") from exc
