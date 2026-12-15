"""X-API-Key 헤더 기반 인증 의존성 (알림 pull API 전용)."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_keys import hash_api_key, is_well_formed_api_key
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.database import get_db
from app.models.user import User, UserApiKey

API_KEY_HEADER = "X-API-Key"
# polling 마다 쓰기·커밋하지 않도록 last_used_at 은 이 간격으로만 갱신한다.
LAST_USED_WRITE_INTERVAL = timedelta(seconds=60)
# 형식은 맞지만 없는 키로 DB 를 두드리는 요청 상한 (프로세스 전역).
# 포화되면 1분 동안 DB 조회 없이 429 — 정상 키도 잠시 막히지만 재시도하면 된다.
FAILED_AUTH_LIMIT = 60
FAILED_AUTH_WINDOW_SECONDS = 60
_FAILED_KEY = "invalid-api-key"
failed_auth_limiter = SlidingWindowRateLimiter(FAILED_AUTH_LIMIT, FAILED_AUTH_WINDOW_SECONDS)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API key",
    )


async def get_api_key_user(
    x_api_key: Optional[str] = Header(default=None, alias=API_KEY_HEADER),
    db: AsyncSession = Depends(get_db),
) -> User:
    """유효(미폐기) API 키의 소유자를 반환한다. 형식이 틀리면 DB 조회 없이 401."""
    if not x_api_key or not is_well_formed_api_key(x_api_key):
        raise _unauthorized()
    if failed_auth_limiter.is_exhausted(_FAILED_KEY):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many invalid API key attempts. Retry later.",
        )

    result = await db.execute(
        select(UserApiKey, User)
        .join(User, User.user_id == UserApiKey.user_id)
        .where(
            UserApiKey.key_hash == hash_api_key(x_api_key),
            UserApiKey.revoked_at.is_(None),
        )
    )
    row = result.first()
    if row is None:
        failed_auth_limiter.allow(_FAILED_KEY)
        raise _unauthorized()

    key, user = row
    now = datetime.now(timezone.utc)
    if key.last_used_at is None or now - key.last_used_at >= LAST_USED_WRITE_INTERVAL:
        key.last_used_at = now
        await db.commit()
    return user
