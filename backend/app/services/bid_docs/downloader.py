"""공고문 첨부파일 다운로더.

SSRF/본문 주입 방지: 나라장터 호스트의 https(443) 만 허용하고, 리다이렉트도 매 홉마다
다시 검사한다. 프록시 환경변수는 무시한다. (실측: 첨부 URL 은 모두 https://www.g2b.go.kr)
크기 상한: Content-Length 와 실제 스트림 양쪽에서 확인한다.
시간 상한: httpx timeout 은 읽기 1회 기준이라 전체 다운로드에 별도 상한을 둔다.
"""
import asyncio
from urllib.parse import urljoin, urlsplit

import httpx

ALLOWED_HOSTS = frozenset({"www.g2b.go.kr", "g2b.go.kr"})
ALLOWED_PORTS = (None, 443)
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
MAX_REDIRECTS = 2
DOWNLOAD_TIMEOUT_SECONDS = 30.0
DOWNLOAD_TOTAL_TIMEOUT_SECONDS = 90.0


class DownloadError(Exception):
    pass


def is_allowed_doc_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    try:
        port = parts.port
    except ValueError:
        return False
    return (
        parts.scheme == "https"
        and parts.username is None
        and parts.password is None
        and (parts.hostname or "").lower() in ALLOWED_HOSTS
        and port in ALLOWED_PORTS
    )


def new_download_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        trust_env=False, follow_redirects=False, timeout=DOWNLOAD_TIMEOUT_SECONDS
    )


async def download_document(
    client: httpx.AsyncClient,
    url: str,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
) -> bytes:
    try:
        return await asyncio.wait_for(
            _download(client, url, max_bytes), timeout=DOWNLOAD_TOTAL_TIMEOUT_SECONDS
        )
    except asyncio.TimeoutError as exc:
        raise DownloadError("download timed out") from exc


async def _download(client: httpx.AsyncClient, url: str, max_bytes: int) -> bytes:
    for _ in range(MAX_REDIRECTS + 1):
        if not is_allowed_doc_url(url):
            raise DownloadError("url not allowed")
        async with client.stream("GET", url, follow_redirects=False, timeout=DOWNLOAD_TIMEOUT_SECONDS) as resp:
            if resp.is_redirect:
                url = urljoin(url, resp.headers.get("location", ""))
                continue
            if resp.status_code != 200:
                raise DownloadError(f"HTTP {resp.status_code}")
            length = resp.headers.get("content-length")
            if length and length.isdigit() and int(length) > max_bytes:
                raise DownloadError("file too large")
            chunks, size = [], 0
            async for chunk in resp.aiter_bytes():
                size += len(chunk)
                if size > max_bytes:
                    raise DownloadError("file too large")
                chunks.append(chunk)
            return b"".join(chunks)
    raise DownloadError("too many redirects")
