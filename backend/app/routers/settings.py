from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.db_models import Conversation, Document, User, UserSettings
from app.schemas import UserSettingsOut, UserSettingsUpdate

router = APIRouter(prefix="/settings", tags=["Settings"])


async def _get_or_create_settings(db: AsyncSession, user_id: str) -> UserSettings:
    res = await db.execute(select(UserSettings).where(UserSettings.user_id == user_id))
    rec = res.scalar_one_or_none()
    if not rec:
        rec = UserSettings(user_id=user_id)
        db.add(rec)
        await db.commit()
        await db.refresh(rec)
    return rec


@router.get("", response_model=UserSettingsOut)
async def get_settings_endpoint(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _get_or_create_settings(db, current_user.id)


@router.patch("", response_model=UserSettingsOut)
async def update_settings_endpoint(
    payload: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rec = await _get_or_create_settings(db, current_user.id)
    if payload.theme is not None:
        rec.theme = payload.theme
    if payload.voice_output_enabled is not None:
        rec.voice_output_enabled = payload.voice_output_enabled
    if payload.language is not None:
        rec.language = payload.language
    if payload.notifications_enabled is not None:
        rec.notifications_enabled = payload.notifications_enabled
    await db.commit()
    await db.refresh(rec)
    return rec


@router.delete("/conversations")
async def clear_all_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(delete(Conversation).where(Conversation.user_id == current_user.id))
    await db.commit()
    return {"cleared": True}


@router.delete("/documents")
async def clear_all_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(delete(Document).where(Document.user_id == current_user.id))
    await db.commit()
    return {"cleared": True}
