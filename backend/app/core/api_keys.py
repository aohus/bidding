"""개인 API 키 (서버 간 호출용) 생성/해시 유틸.

키는 32바이트 난수라 엔트로피가 충분하므로 느린 해시(bcrypt)가 필요 없다.
DB 에는 SHA-256 해시만 저장하고, 해시로 바로 조회한다.
"""
import hashlib
import re
import secrets

API_KEY_PREFIX = "bk_"
API_KEY_RANDOM_BYTES = 32
DISPLAY_PREFIX_CHARS = 6
# token_urlsafe(32) → 43자
_API_KEY_PATTERN = re.compile(rf"^{API_KEY_PREFIX}[A-Za-z0-9_-]{{43}}$")


def hash_api_key(plain: str) -> str:
    return hashlib.sha256(plain.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """(평문 키, 표시용 prefix, 해시) 를 반환한다. 평문은 발급 응답에서 한 번만 노출."""
    plain = API_KEY_PREFIX + secrets.token_urlsafe(API_KEY_RANDOM_BYTES)
    display_prefix = plain[: len(API_KEY_PREFIX) + DISPLAY_PREFIX_CHARS]
    return plain, display_prefix, hash_api_key(plain)


def is_well_formed_api_key(value: str) -> bool:
    return bool(_API_KEY_PATTERN.match(value or ""))
