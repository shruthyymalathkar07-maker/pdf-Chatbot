from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.db_models import UsageEvent
from app.schemas import ImageUsageAllowanceOut

settings = get_settings()


async def get_image_generation_allowance(
    db: AsyncSession,
    user_id: str,
) -> ImageUsageAllowanceOut:
    """
    Enforce a rolling 24-hour free-tier limit on SUCCESSFUL image generations.
    Failed generations are never counted against the user's quota.
    """
    limit = settings.FREE_IMAGE_GEN_LIMIT
    window_hours = settings.FREE_IMAGE_GEN_WINDOW_HOURS
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(hours=window_hours)

    stmt = (
        select(UsageEvent.created_at)
        .where(
            UsageEvent.user_id == user_id,
            UsageEvent.event_type == "image_generation",
            UsageEvent.status == "success",
            UsageEvent.created_at >= window_start,
        )
        .order_by(UsageEvent.created_at.asc())
    )
    result = await db.execute(stmt)
    timestamps = list(result.scalars().all())
    used = len(timestamps)
    remaining = max(0, limit - used)
    allowed = used < limit

    next_reset_at: Optional[datetime] = None
    if not allowed and timestamps:
        oldest = timestamps[0]
        if oldest.tzinfo is None:
            oldest = oldest.replace(tzinfo=timezone.utc)
        next_reset_at = oldest + timedelta(hours=window_hours)

    return ImageUsageAllowanceOut(
        limit=limit,
        used=used,
        remaining=remaining,
        allowed=allowed,
        window_hours=window_hours,
        next_reset_at=next_reset_at,
    )


async def record_usage_event(
    db: AsyncSession,
    user_id: str,
    event_type: str,
    status: str = "success",
    meta: Optional[dict] = None,
) -> UsageEvent:
    event = UsageEvent(
        user_id=user_id,
        event_type=event_type,
        status=status,
        meta_json=meta,
    )
    db.add(event)
    await db.commit()
    await db.refresh(event)
    return event
