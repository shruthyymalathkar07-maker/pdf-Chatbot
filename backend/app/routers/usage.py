from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.db_models import Document, UsageEvent, User
from app.schemas import ImageUsageAllowanceOut
from app.services.usage_service import get_image_generation_allowance

router = APIRouter(prefix="/usage", tags=["Usage"])


@router.get("/image-allowance", response_model=ImageUsageAllowanceOut)
async def image_allowance(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await get_image_generation_allowance(db, current_user.id)


@router.get("/summary")
async def usage_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    allowance = await get_image_generation_allowance(db, current_user.id)
    doc_count_res = await db.execute(
        select(func.count(Document.id)).where(Document.user_id == current_user.id)
    )
    rag_count_res = await db.execute(
        select(func.count(UsageEvent.id)).where(
            UsageEvent.user_id == current_user.id,
            UsageEvent.event_type == "rag_query",
            UsageEvent.status == "success",
        )
    )
    return {
        "image_generation": allowance.model_dump(mode="json"),
        "documents_count": int(doc_count_res.scalar_one() or 0),
        "rag_queries_count": int(rag_count_res.scalar_one() or 0),
    }
