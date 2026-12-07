from fastapi import HTTPException, status

from app.core.config import get_settings

settings = get_settings()


async def transcribe_audio_bytes(audio_bytes: bytes, filename: str = "audio.webm") -> tuple[str, str]:
    """Returns (transcript_text, provider_name)."""
    provider = settings.STT_PROVIDER.lower()

    if provider == "openai":
        if not settings.OPENAI_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OPENAI_API_KEY is not configured for backend STT.",
            )
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        resp = await client.audio.transcriptions.create(
            model=settings.OPENAI_STT_MODEL,
            file=(filename, audio_bytes),
        )
        return resp.text or "", "openai"

    if provider == "gemini":
        if not settings.GEMINI_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="GEMINI_API_KEY is not configured for Gemini audio transcription.",
            )
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        part = types.Part.from_bytes(data=audio_bytes, mime_type="audio/webm")
        resp = await client.aio.models.generate_content(
            model=settings.GEMINI_CHAT_MODEL,
            contents=[part, "Transcribe the speech in this audio accurately. Return only the transcript."],
        )
        return (resp.text or "").strip(), "gemini"

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Backend STT is set to browser mode; use browser Web Speech API or configure OPENAI_API_KEY / GEMINI_API_KEY.",
    )


async def synthesize_speech_bytes(text: str) -> tuple[bytes, str, str]:
    """Returns (audio_bytes, mime_type, provider_name)."""
    provider = settings.TTS_PROVIDER.lower()
    if provider == "openai":
        if not settings.OPENAI_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OPENAI_API_KEY is not configured for backend TTS.",
            )
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        resp = await client.audio.speech.create(
            model=settings.OPENAI_TTS_MODEL,
            voice=settings.OPENAI_TTS_VOICE,
            input=text[:4096],
        )
        return resp.content, "audio/mpeg", "openai"

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Backend TTS is set to browser mode; use browser speechSynthesis or configure OPENAI_API_KEY.",
    )
