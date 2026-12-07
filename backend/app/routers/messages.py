import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.db_models import Conversation, Message, User
from app.schemas import MessageCreate, MessageOut
from app.services.ai_provider import get_llm_provider

router = APIRouter(prefix="/messages", tags=["Messages"])

SYSTEM_PROMPT = (
    "You are a helpful, accurate, and thoughtful multimodal AI assistant. "
    "Respond clearly in Markdown. When you are unsure, say so honestly."
)


async def _get_or_create_conversation(
    db: AsyncSession, user: User, conversation_id: str | None, first_message: str
) -> Conversation:
    if conversation_id:
        res = await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user.id,
            )
        )
        conv = res.scalar_one_or_none()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return conv

    title = (first_message.strip()[:56] + "...") if len(first_message.strip()) > 56 else (first_message.strip() or "New Chat")
    conv = Conversation(user_id=user.id, title=title)
    db.add(conv)
    await db.flush()
    return conv


async def _load_history(db: AsyncSession, conversation_id: str, limit: int = 20) -> list[dict[str, str]]:
    res = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    msgs = list(res.scalars().all())[-limit:]
    return [{"role": m.role, "content": m.content} for m in msgs if m.role in ("user", "assistant")]


@router.post("/send")
async def send_message(
    payload: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not payload.content.strip():
        raise HTTPException(status_code=400, detail="Message content cannot be empty.")

    conv = await _get_or_create_conversation(db, current_user, payload.conversation_id, payload.content)
    user_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="user",
        content=payload.content.strip(),
        modality=payload.modality,
    )
    db.add(user_msg)
    conv.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user_msg)

    history = await _load_history(db, conv.id)
    llm = get_llm_provider()
    reply_text = await llm.generate_chat(history, system_prompt=SYSTEM_PROMPT)

    assistant_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="assistant",
        content=reply_text,
        modality="text",
    )
    db.add(assistant_msg)
    conv.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(assistant_msg)

    return {
        "conversation_id": conv.id,
        "conversation_title": conv.title,
        "user_message": MessageOut.model_validate(user_msg),
        "assistant_message": MessageOut.model_validate(assistant_msg),
    }


@router.post("/stream")
async def stream_message(
    payload: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not payload.content.strip():
        raise HTTPException(status_code=400, detail="Message content cannot be empty.")

    conv = await _get_or_create_conversation(db, current_user, payload.conversation_id, payload.content)
    user_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="user",
        content=payload.content.strip(),
        modality=payload.modality,
    )
    db.add(user_msg)
    conv.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user_msg)

    history = await _load_history(db, conv.id)
    llm = get_llm_provider()

    async def event_stream():
        yield f"data: {json.dumps({'type': 'meta', 'conversation_id': conv.id, 'conversation_title': conv.title, 'user_message_id': user_msg.id})}\n\n"
        full_chunks: list[str] = []
        try:
            async for delta in llm.stream_chat(history, system_prompt=SYSTEM_PROMPT):
                full_chunks.append(delta)
                yield f"data: {json.dumps({'type': 'delta', 'delta': delta})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'error': str(exc)})}\n\n"
            return

        full_text = "".join(full_chunks).strip()
        assistant_msg = Message(
            conversation_id=conv.id,
            user_id=current_user.id,
            role="assistant",
            content=full_text,
            modality="text",
        )
        db.add(assistant_msg)
        conv.updated_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(assistant_msg)

        yield f"data: {json.dumps({'type': 'done', 'message_id': assistant_msg.id, 'content': full_text})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/{conversation_id}/regenerate", response_model=MessageOut)
async def regenerate_last_response(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv_res = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
    )
    conv = conv_res.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    res = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.user_id == current_user.id)
        .order_by(Message.created_at.asc())
    )
    msgs = list(res.scalars().all())
    if not msgs:
        raise HTTPException(status_code=400, detail="No messages to regenerate.")

    if msgs[-1].role == "assistant":
        await db.delete(msgs[-1])
        await db.commit()
        msgs = msgs[:-1]

    history = [{"role": m.role, "content": m.content} for m in msgs[-20:] if m.role in ("user", "assistant")]
    llm = get_llm_provider()
    new_text = await llm.generate_chat(history, system_prompt=SYSTEM_PROMPT)

    assistant_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="assistant",
        content=new_text,
        modality="text",
    )
    db.add(assistant_msg)
    conv.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(assistant_msg)
    return assistant_msg
