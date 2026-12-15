"""개인 API 키 발급·조회·폐기 (로그인 사용자, JWT 인증)."""
from datetime import datetime, timezone
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.core.api_keys import generate_api_key
from app.db.database import get_db
from app.models.user import User, UserApiKey
from app.schemas.alert import ApiKeyCreate, ApiKeyCreated, ApiKeyResponse

router = APIRouter(prefix="/alerts/keys", tags=["Alerts"])

MAX_ACTIVE_KEYS_PER_USER = 5


@router.post("", response_model=ApiKeyCreated, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    payload: ApiKeyCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """API 키를 발급한다. 평문 키는 이 응답에서만 확인할 수 있다."""
    active_count = (
        await db.execute(
            select(func.count())
            .select_from(UserApiKey)
            .where(
                UserApiKey.user_id == current_user.user_id,
                UserApiKey.revoked_at.is_(None),
            )
        )
    ).scalar_one()
    if active_count >= MAX_ACTIVE_KEYS_PER_USER:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"API 키는 최대 {MAX_ACTIVE_KEYS_PER_USER}개까지 발급할 수 있습니다.",
        )

    plain, display_prefix, key_hash = generate_api_key()
    key = UserApiKey(
        user_id=current_user.user_id,
        name=payload.name,
        key_prefix=display_prefix,
        key_hash=key_hash,
    )
    db.add(key)
    await db.commit()
    await db.refresh(key)

    return ApiKeyCreated(
        key_id=key.key_id,
        name=key.name,
        key_prefix=key.key_prefix,
        created_at=key.created_at,
        last_used_at=None,
        key=plain,
    )


@router.get("", response_model=List[ApiKeyResponse])
async def list_api_keys(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(UserApiKey)
        .where(
            UserApiKey.user_id == current_user.user_id,
            UserApiKey.revoked_at.is_(None),
        )
        .order_by(UserApiKey.created_at.desc())
    )
    return result.scalars().all()


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    key_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(UserApiKey).where(
            UserApiKey.key_id == key_id,
            UserApiKey.user_id == current_user.user_id,
            UserApiKey.revoked_at.is_(None),
        )
    )
    key = result.scalar_one_or_none()
    if key is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")

    key.revoked_at = datetime.now(timezone.utc)
    await db.commit()
