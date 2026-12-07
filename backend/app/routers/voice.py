from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.db_models import User, VoiceSession
from app.services.ai_provider import get_llm_provider
from app.services.voice_service import synthesize_speech_bytes, transcribe_audio_bytes

router = APIRouter(prefix="/voice", tags=["Voice"])
settings = get_settings()


class SynthesizeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4096)


class VoiceChatLogRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[str] = None


@router.get("/config")
async def voice_config():
    return {
        "stt_provider": settings.STT_PROVIDER,
        "tts_provider": settings.TTS_PROVIDER,
        "backend_stt_available": bool(
            (settings.STT_PROVIDER == "openai" and settings.OPENAI_API_KEY)
            or (settings.STT_PROVIDER == "gemini" and settings.GEMINI_API_KEY)
        ),
        "backend_tts_available": bool(settings.TTS_PROVIDER == "openai" and settings.OPENAI_API_KEY),
    }


@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    data = await file.read()
    text, provider = await transcribe_audio_bytes(data, filename=file.filename or "audio.webm")
    return {"transcript": text, "provider": provider}


@router.post("/synthesize")
async def synthesize_speech(
    payload: SynthesizeRequest,
    current_user: User = Depends(get_current_user),
):
    audio_bytes, mime_type, _provider = await synthesize_speech_bytes(payload.text)
    return Response(content=audio_bytes, media_type=mime_type)


@router.post("/turn")
async def voice_turn(
    transcript: str = Form(...),
    conversation_id: Optional[str] = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    llm = get_llm_provider()
    reply = await llm.generate_chat(
        [{"role": "user", "content": transcript}],
        system_prompt="You are a concise, natural-sounding voice AI assistant. Keep responses clear and conversational.",
    )
    vs = VoiceSession(
        user_id=current_user.id,
        conversation_id=conversation_id,
        transcript=transcript,
        response_text=reply,
        stt_provider=settings.STT_PROVIDER,
        tts_provider=settings.TTS_PROVIDER,
    )
    db.add(vs)
    await db.commit()
    return {"transcript": transcript, "response_text": reply, "voice_session_id": vs.id}
