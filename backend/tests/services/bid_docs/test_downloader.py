"""공고문 다운로더 — g2b 호스트 허용목록 / 크기 상한 / 리다이렉트 검증."""
import asyncio

import httpx
import pytest

from app.services.bid_docs.downloader import (
    DownloadError,
    download_document,
    is_allowed_doc_url,
)

pytestmark = pytest.mark.asyncio

OK_URL = "https://www.g2b.go.kr/pn/file/download?fileSeq=1"


@pytest.mark.parametrize(
    "url,allowed",
    [
        (OK_URL, True),
        ("https://www.g2b.go.kr:443/a.pdf", True),
        ("https://g2b.go.kr/a.pdf", True),
        ("http://www.g2b.go.kr/a.pdf", False),  # 평문 http 는 MITM 으로 본문 주입 가능
        ("https://www.g2b.go.kr:8081/a.pdf", False),
        ("https://old.g2b.go.kr/a.pdf", False),  # 방치된 서브도메인 신뢰 안 함
        ("https://evil.com/a.pdf", False),
        ("https://g2b.go.kr.evil.com/a.pdf", False),
        ("https://evilg2b.go.kr/a.pdf", False),
        ("https://user:pw@www.g2b.go.kr/a.pdf", False),
        ("ftp://www.g2b.go.kr/a.pdf", False),
        ("file:///etc/passwd", False),
        ("https://127.0.0.1/a.pdf", False),
        ("", False),
    ],
)
def test_allowlist(url, allowed):
    assert is_allowed_doc_url(url) is allowed


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_downloads_body():
    async with _client(lambda req: httpx.Response(200, content=b"%PDF-1.4 data")) as client:
        assert await download_document(client, OK_URL) == b"%PDF-1.4 data"


async def test_rejects_disallowed_url_without_request():
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(200)

    async with _client(handler) as client:
        with pytest.raises(DownloadError):
            await download_document(client, "https://evil.com/a.pdf")
    assert calls == []


async def test_rejects_large_content_length():
    async with _client(lambda req: httpx.Response(200, headers={"content-length": "999999"}, content=b"x")) as client:
        with pytest.raises(DownloadError):
            await download_document(client, OK_URL, max_bytes=1000)


async def test_rejects_large_stream_without_length():
    async def chunks():
        yield b"x" * 600
        yield b"x" * 600

    def handler(req):
        return httpx.Response(200, content=chunks())

    async with _client(handler) as client:
        with pytest.raises(DownloadError):
            await download_document(client, OK_URL, max_bytes=1000)


async def test_follows_redirect_within_allowlist_only():
    def handler(req):
        if req.url.path == "/start":
            return httpx.Response(302, headers={"location": "https://www.g2b.go.kr/final"})
        if req.url.path == "/evil":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})
        return httpx.Response(200, content=b"ok")

    async with _client(handler) as client:
        assert await download_document(client, "https://www.g2b.go.kr/start") == b"ok"
        with pytest.raises(DownloadError):
            await download_document(client, "https://www.g2b.go.kr/evil")


async def test_non_200_is_error():
    async with _client(lambda req: httpx.Response(404)) as client:
        with pytest.raises(DownloadError):
            await download_document(client, OK_URL)


async def test_total_timeout_bounds_slow_trickle(monkeypatch):
    from app.services.bid_docs import downloader

    monkeypatch.setattr(downloader, "DOWNLOAD_TOTAL_TIMEOUT_SECONDS", 0.2)

    async def trickle():
        for _ in range(100):
            await asyncio.sleep(0.05)
            yield b"x"

    async with _client(lambda req: httpx.Response(200, content=trickle())) as client:
        with pytest.raises(DownloadError):
            await download_document(client, OK_URL)


async def test_client_ignores_proxy_env_and_redirects():
    from app.services.bid_docs.downloader import new_download_client

    async with new_download_client() as client:
        assert client._trust_env is False
        assert client.follow_redirects is False
