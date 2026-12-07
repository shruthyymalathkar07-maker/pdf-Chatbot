from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.db_models import (
    Conversation,
    EditedImage,
    GeneratedImage,
    Message,
    UploadedFile,
    User,
)
from app.schemas import ImageEditRequest, ImageGenerateRequest, ImageUnderstandRequest
from app.services.ai_provider import get_llm_provider
from app.services.image_service import edit_image_bytes, generate_image_bytes
from app.services.storage_service import build_storage_key, get_storage_backend
from app.services.usage_service import get_image_generation_allowance, record_usage_event

router = APIRouter(prefix="/images", tags=["Images"])


async def _get_or_create_conv(db: AsyncSession, user: User, conv_id: str | None, fallback_title: str) -> Conversation:
    if conv_id:
        res = await db.execute(
            select(Conversation).where(Conversation.id == conv_id, Conversation.user_id == user.id)
        )
        conv = res.scalar_one_or_none()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return conv
    conv = Conversation(user_id=user.id, title=fallback_title[:56])
    db.add(conv)
    await db.flush()
    return conv


@router.post("/understand")
async def understand_image(
    payload: ImageUnderstandRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(UploadedFile).where(
            UploadedFile.id == payload.file_id,
            UploadedFile.user_id == current_user.id,
        )
    )
    uploaded = res.scalar_one_or_none()
    if not uploaded:
        raise HTTPException(status_code=404, detail="Uploaded image not found")

    storage = get_storage_backend()
    img_bytes = await storage.get_bytes(uploaded.storage_key)

    conv = await _get_or_create_conv(db, current_user, payload.conversation_id, payload.question)
    user_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="user",
        content=payload.question,
        modality="vision",
        attachments_json=[
            {
                "file_id": uploaded.id,
                "filename": uploaded.original_filename,
                "content_type": uploaded.content_type,
                "file_kind": "image",
                "url": f"/files/{uploaded.id}",
            }
        ],
    )
    db.add(user_msg)
    await db.flush()

    llm = get_llm_provider()
    analysis = await llm.analyze_image(img_bytes, uploaded.content_type, payload.question)

    assistant_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="assistant",
        content=analysis,
        modality="vision",
    )
    db.add(assistant_msg)
    conv.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(assistant_msg)

    return {
        "conversation_id": conv.id,
        "message_id": assistant_msg.id,
        "analysis": analysis,
    }


@router.post("/generate")
async def generate_image(
    payload: ImageGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    allowance = await get_image_generation_allowance(db, current_user.id)
    if not allowance.allowed:
        reset_str = allowance.next_reset_at.isoformat() if allowance.next_reset_at else "later"
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": f"Free-tier limit of {allowance.limit} image generations per {allowance.window_hours} hours reached.",
                "next_reset_at": reset_str,
                "allowance": allowance.model_dump(mode="json"),
            },
        )

    try:
        img_bytes, mime_type, provider_name, model_name = await generate_image_bytes(payload.prompt)
    except HTTPException:
        # Failed generations do NOT count against the 3-per-24h quota
        await record_usage_event(db, current_user.id, "image_generation", status="failed")
        raise
    except Exception as exc:
        await record_usage_event(db, current_user.id, "image_generation", status="failed")
        raise HTTPException(status_code=502, detail=f"Image generation failed: {exc}") from exc

    storage = get_storage_backend()
    key = build_storage_key(current_user.id, "generated_image", "generated.png")
    await storage.put_bytes(key, img_bytes, mime_type)

    uploaded = UploadedFile(
        user_id=current_user.id,
        original_filename="generated.png",
        content_type=mime_type,
        size_bytes=len(img_bytes),
        storage_key=key,
        file_kind="image",
    )
    db.add(uploaded)
    await db.flush()

    conv = await _get_or_create_conv(db, current_user, payload.conversation_id, f"Image: {payload.prompt}")
    gen_record = GeneratedImage(
        user_id=current_user.id,
        conversation_id=conv.id,
        file_id=uploaded.id,
        prompt=payload.prompt,
        provider=provider_name,
        model_name=model_name,
    )
    db.add(gen_record)

    user_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="user",
        content=payload.prompt,
        modality="image_gen",
    )
    db.add(user_msg)

    assistant_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="assistant",
        content=f"Generated image for: *{payload.prompt}*",
        modality="image_gen",
        attachments_json=[
            {
                "file_id": uploaded.id,
                "filename": "generated.png",
                "content_type": mime_type,
                "file_kind": "image",
                "url": f"/files/{uploaded.id}",
            }
        ],
    )
    db.add(assistant_msg)
    conv.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(assistant_msg)

    # Count ONLY successful image generations
    await record_usage_event(
        db,
        current_user.id,
        "image_generation",
        status="success",
        meta={"generated_image_id": gen_record.id},
    )
    updated_allowance = await get_image_generation_allowance(db, current_user.id)

    return {
        "conversation_id": conv.id,
        "message_id": assistant_msg.id,
        "file_id": uploaded.id,
        "image_url": f"/files/{uploaded.id}",
        "allowance": updated_allowance.model_dump(mode="json"),
    }


@router.post("/edit")
async def edit_image(
    payload: ImageEditRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    src_res = await db.execute(
        select(UploadedFile).where(
            UploadedFile.id == payload.source_file_id,
            UploadedFile.user_id == current_user.id,
        )
    )
    source_file = src_res.scalar_one_or_none()
    if not source_file:
        raise HTTPException(status_code=404, detail="Source image not found")

    storage = get_storage_backend()
    source_bytes = await storage.get_bytes(source_file.storage_key)

    edited_bytes, mime_type, provider_name = await edit_image_bytes(
        source_bytes=source_bytes,
        source_mime=source_file.content_type,
        instruction=payload.instruction,
    )

    key = build_storage_key(current_user.id, "edited_image", "edited.png")
    await storage.put_bytes(key, edited_bytes, mime_type)

    edited_file = UploadedFile(
        user_id=current_user.id,
        original_filename=f"edited_{source_file.original_filename}",
        content_type=mime_type,
        size_bytes=len(edited_bytes),
        storage_key=key,
        file_kind="image",
    )
    db.add(edited_file)
    await db.flush()

    conv = await _get_or_create_conv(db, current_user, payload.conversation_id, f"Edit: {payload.instruction}")
    edit_rec = EditedImage(
        user_id=current_user.id,
        conversation_id=conv.id,
        source_file_id=source_file.id,
        edited_file_id=edited_file.id,
        instruction=payload.instruction,
        provider=provider_name,
    )
    db.add(edit_rec)

    user_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="user",
        content=payload.instruction,
        modality="image_edit",
        attachments_json=[
            {
                "file_id": source_file.id,
                "filename": source_file.original_filename,
                "content_type": source_file.content_type,
                "file_kind": "image",
                "url": f"/files/{source_file.id}",
            }
        ],
    )
    db.add(user_msg)

    assistant_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="assistant",
        content=f"Edited image: *{payload.instruction}*",
        modality="image_edit",
        attachments_json=[
            {
                "file_id": edited_file.id,
                "filename": edited_file.original_filename,
                "content_type": mime_type,
                "file_kind": "image",
                "url": f"/files/{edited_file.id}",
                "source_file_id": source_file.id,
                "source_url": f"/files/{source_file.id}",
            }
        ],
    )
    db.add(assistant_msg)
    conv.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(assistant_msg)

    await record_usage_event(db, current_user.id, "image_edit", status="success")

    return {
        "conversation_id": conv.id,
        "message_id": assistant_msg.id,
        "source_file_id": source_file.id,
        "source_url": f"/files/{source_file.id}",
        "edited_file_id": edited_file.id,
        "edited_url": f"/files/{edited_file.id}",
    }


@router.get("/history")
async def image_history(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    gen_res = await db.execute(
        select(GeneratedImage)
        .where(GeneratedImage.user_id == current_user.id)
        .order_by(desc(GeneratedImage.created_at))
        .limit(30)
    )
    return [
        {
            "id": g.id,
            "file_id": g.file_id,
            "url": f"/files/{g.file_id}",
            "prompt": g.prompt,
            "provider": g.provider,
            "created_at": g.created_at,
        }
        for g in gen_res.scalars().all()
    ]
