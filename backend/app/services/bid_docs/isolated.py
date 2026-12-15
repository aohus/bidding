"""신뢰할 수 없는 공고문 파일의 텍스트 추출을 별도 프로세스에서 실행한다.

스레드(asyncio.to_thread)는 타임아웃이 나도 멈출 수 없고, 순수 파이썬 파싱은 GIL 을
잡아 이벤트 루프까지 굳힌다. 문서마다 extract_worker 를 서브프로세스로 띄워
(rlimit 적용) 비동기로 기다리고, 시간 안에 끝나지 않으면 kill 한다.
실패·시간초과·자원초과는 모두 UnsupportedDocument 로 통일된다.
"""
import asyncio
import json
import sys
from pathlib import Path

from app.services.bid_docs.text_extract import UnsupportedDocument

EXTRACT_TIMEOUT_SECONDS = 60.0
# `app` 패키지가 import 되는 디렉터리 (backend/). 실행 위치와 무관하게 워커를 찾는다.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
WORKER_ARGS: list[str] = ["-m", "app.services.bid_docs.extract_worker"]


async def extract_text_isolated(data: bytes, timeout: float = EXTRACT_TIMEOUT_SECONDS) -> str:
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        *WORKER_ARGS,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        cwd=str(PROJECT_ROOT),
    )
    try:
        stdout, _ = await asyncio.wait_for(proc.communicate(data), timeout=timeout)
    except asyncio.TimeoutError as exc:
        proc.kill()
        await proc.wait()
        raise UnsupportedDocument("extraction timeout") from exc

    try:
        result = json.loads(stdout) if proc.returncode == 0 else None
    except ValueError:
        result = None
    if not isinstance(result, dict):  # rlimit 등으로 워커가 죽음
        raise UnsupportedDocument("extraction worker died")
    if result.get("status") == "ok" and isinstance(result.get("text"), str):
        return result["text"]
    raise UnsupportedDocument(str(result.get("error") or "extraction failed"))
