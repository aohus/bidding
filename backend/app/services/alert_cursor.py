"""알림 API 페이지 커서 — JSON 배열을 URL-safe base64 로 감싼 불투명 문자열."""
import base64
import binascii
import json
from typing import Any

MAX_CURSOR_LENGTH = 300


def encode_cursor(*parts: Any) -> str:
    raw = json.dumps(list(parts), separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor: str, n_parts: int) -> list[Any]:
    """형식이 틀리면 ValueError."""
    if not cursor or len(cursor) > MAX_CURSOR_LENGTH:
        raise ValueError("invalid cursor")
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        parts = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    except (binascii.Error, UnicodeError, ValueError) as exc:
        raise ValueError("invalid cursor") from exc
    if not isinstance(parts, list) or len(parts) != n_parts:
        raise ValueError("invalid cursor")
    if any(isinstance(p, (dict, list)) for p in parts):
        raise ValueError("invalid cursor")
    return parts
