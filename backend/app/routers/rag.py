from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.db_models import Conversation, Message, User
from app.schemas import RagQueryRequest, RagQueryResponse
from app.services.rag_service import answer_rag_question
from app.services.usage_service import record_usage_event

router = APIRouter(prefix="/rag", tags=["RAG"])


@router.post("/query", response_model=RagQueryResponse)
async def query_pdf_rag(
    payload: RagQueryRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = None
    if payload.conversation_id:
        res = await db.execute(
            select(Conversation).where(
                Conversation.id == payload.conversation_id,
                Conversation.user_id == current_user.id,
            )
        )
        conv = res.scalar_one_or_none()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        title = payload.question.strip()[:56]
        conv = Conversation(
            user_id=current_user.id,
            title=title or "PDF Q&A",
            active_document_id=payload.document_ids[0] if payload.document_ids else None,
        )
        db.add(conv)
        await db.flush()

    user_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="user",
        content=payload.question.strip(),
        modality="pdf_rag",
    )
    db.add(user_msg)
    await db.flush()

    answer, grounded, citations = await answer_rag_question(
        db=db,
        user_id=current_user.id,
        question=payload.question.strip(),
        document_ids=payload.document_ids,
        style=payload.style,
    )

    citations_data = [c.model_dump() for c in citations]
    assistant_msg = Message(
        conversation_id=conv.id,
        user_id=current_user.id,
        role="assistant",
        content=answer,
        modality="pdf_rag",
        citations_json=citations_data,
        meta_json={"grounded": grounded, "style": payload.style},
    )
    db.add(assistant_msg)
    conv.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(assistant_msg)

    await record_usage_event(db, current_user.id, "rag_query", status="success")

    return RagQueryResponse(
        answer=answer,
        grounded=grounded,
        citations=citations,
        conversation_id=conv.id,
        message_id=assistant_msg.id,
    )
