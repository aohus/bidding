from datetime import datetime, timezone
from typing import List
from uuid import UUID

from app.api.auth import get_current_user
from app.db.database import get_db
from app.models.user import SavedSearch, User, UserPreference
from app.schemas.alert import SavedSearchAlertUpdate
from app.schemas.user import (
    SavedSearchCreate,
    SavedSearchResponse,
    UserPreferenceCreate,
    UserPreferenceResponse,
)
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/preferences", tags=["User Preferences"])


@router.post("", response_model=UserPreferenceResponse, status_code=status.HTTP_201_CREATED)
async def create_or_update_preference(
    preference_data: UserPreferenceCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create or update user's default search preferences."""
    # Check if preference already exists
    result = await db.execute(
        select(UserPreference).where(UserPreference.user_id == current_user.user_id)
    )
    existing_preference = result.scalar_one_or_none()
    
    if existing_preference:
        # Update existing preference
        existing_preference.search_conditions = preference_data.search_conditions
        await db.commit()
        await db.refresh(existing_preference)
        return existing_preference
    else:
        # Create new preference
        new_preference = UserPreference(
            user_id=current_user.user_id,
            search_conditions=preference_data.search_conditions
        )
        db.add(new_preference)
        await db.commit()
        await db.refresh(new_preference)
        return new_preference


@router.get("", response_model=UserPreferenceResponse)
async def get_preference(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get user's default search preferences."""
    result = await db.execute(
        select(UserPreference).where(UserPreference.user_id == current_user.user_id)
    )
    preference = result.scalar_one_or_none()
    
    if not preference:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No preferences found"
        )
    
    return preference


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_preference(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete user's default search preferences."""
    await db.execute(
        delete(UserPreference).where(UserPreference.user_id == current_user.user_id)
    )
    await db.commit()
    return None


@router.post("/searches", response_model=SavedSearchResponse, status_code=status.HTTP_201_CREATED)
async def create_saved_search(
    search_data: SavedSearchCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a new saved search."""
    new_search = SavedSearch(
        user_id=current_user.user_id,
        search_name=search_data.search_name,
        filters=search_data.filters
    )
    
    db.add(new_search)
    await db.commit()
    await db.refresh(new_search)
    
    return new_search


@router.get("/searches", response_model=List[SavedSearchResponse])
async def get_saved_searches(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get all saved searches for current user."""
    result = await db.execute(
        select(SavedSearch).where(SavedSearch.user_id == current_user.user_id)
    )
    searches = result.scalars().all()
    
    return searches


@router.delete("/searches/{search_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_saved_search(
    search_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a saved search."""
    result = await db.execute(
        select(SavedSearch).where(
            SavedSearch.search_id == search_id,
            SavedSearch.user_id == current_user.user_id
        )
    )
    search = result.scalar_one_or_none()
    
    if not search:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved search not found"
        )
    
    await db.delete(search)
    await db.commit()
    
    return None

@router.patch("/searches/{search_id}", response_model=SavedSearchResponse)
async def update_saved_search_alert(
    search_id: UUID,
    payload: SavedSearchAlertUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """저장검색의 신규공고 알림 on/off 와 개인 규칙을 변경한다."""
    result = await db.execute(
        select(SavedSearch).where(
            SavedSearch.search_id == search_id,
            SavedSearch.user_id == current_user.user_id
        )
    )
    search = result.scalar_one_or_none()
    if not search:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved search not found"
        )

    if payload.alert_enabled is not None:
        if payload.alert_enabled and not search.alert_enabled:
            search.alert_enabled_at = datetime.now(timezone.utc)
        elif not payload.alert_enabled:
            search.alert_enabled_at = None
        search.alert_enabled = payload.alert_enabled
    if payload.alert_rules is not None:
        search.alert_rules = payload.alert_rules.model_dump()

    await db.commit()
    await db.refresh(search)
    return search
