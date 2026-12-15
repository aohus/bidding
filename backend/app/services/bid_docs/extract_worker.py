"""공고문 텍스트 추출 워커 — `python -m app.services.bid_docs.extract_worker`.

stdin 으로 파일 바이트를 받고, stdout 으로 {"status": "ok"|"unsupported", ...} JSON 한 줄을
쓴다. CPU/메모리 rlimit 을 건 뒤 추출하므로 병적 파일이 앱 프로세스에 영향을 주지 않는다.
"""
import json
import sys

from app.services.bid_docs.text_extract import UnsupportedDocument, extract_text

MEMORY_LIMIT_BYTES = 1024 * 1024 * 1024
CPU_LIMIT_SECONDS = 60


def _limit_resources() -> None:
    try:
        import resource
    except ImportError:  # 비-POSIX
        return
    for limit, value in ((resource.RLIMIT_CPU, CPU_LIMIT_SECONDS), (resource.RLIMIT_AS, MEMORY_LIMIT_BYTES)):
        try:
            resource.setrlimit(limit, (value, value))
        except (ValueError, OSError):
            pass  # macOS 는 RLIMIT_AS 를 지원하지 않는다 (운영 리눅스에서는 적용)


def run(data: bytes) -> dict:
    try:
        return {"status": "ok", "text": extract_text(data)}
    except UnsupportedDocument as exc:
        return {"status": "unsupported", "error": str(exc)}
    except MemoryError:
        return {"status": "unsupported", "error": "memory limit exceeded"}
    except Exception as exc:  # 파서 내부 오류는 문서 문제로 본다
        return {"status": "unsupported", "error": f"extract error: {type(exc).__name__}"}


def main() -> None:
    _limit_resources()
    data = sys.stdin.buffer.read()
    sys.stdout.write(json.dumps(run(data), ensure_ascii=False))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
