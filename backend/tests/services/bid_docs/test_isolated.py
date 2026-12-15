"""별도 프로세스에서 공고문 추출 — 타임아웃 시 kill, 예외는 UnsupportedDocument 로."""
import time

import pytest

from app.services.bid_docs import isolated
from app.services.bid_docs.isolated import extract_text_isolated
from app.services.bid_docs.text_extract import UnsupportedDocument
from tests.services.bid_docs.test_text_extract import make_hwpx, para, section



@pytest.mark.asyncio
async def test_extracts_in_subprocess():
    data = make_hwpx({"Contents/section0.xml": section(para("사전조사"))})
    assert "사전조사" in await extract_text_isolated(data)


@pytest.mark.asyncio
async def test_unsupported_is_propagated():
    with pytest.raises(UnsupportedDocument):
        await extract_text_isolated(b"not a document")


@pytest.mark.asyncio
async def test_timeout_kills_worker(monkeypatch):
    monkeypatch.setattr(isolated, "WORKER_ARGS", ["-c", "import time; time.sleep(60)"])
    start = time.monotonic()
    with pytest.raises(UnsupportedDocument, match="timeout"):
        await extract_text_isolated(b"x", timeout=1.0)
    assert time.monotonic() - start < 10


@pytest.mark.asyncio
async def test_crashed_worker_is_unsupported(monkeypatch):
    monkeypatch.setattr(isolated, "WORKER_ARGS", ["-c", "import sys; sys.exit(3)"])
    with pytest.raises(UnsupportedDocument, match="died"):
        await extract_text_isolated(b"x")


def test_worker_run_maps_errors():
    from app.services.bid_docs.extract_worker import run

    assert run(b"garbage")["status"] == "unsupported"
    data = make_hwpx({"Contents/section0.xml": section(para("본문"))})
    assert run(data) == {"status": "ok", "text": "본문\n"}
