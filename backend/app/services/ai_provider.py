import asyncio
import base64
from collections.abc import AsyncIterator
from typing import Any, Optional, Protocol

from fastapi import HTTPException, status

from app.core.config import get_settings

settings = get_settings()


class LLMProvider(Protocol):
    async def generate_chat(
        self,
        messages: list[dict[str, str]],
        system_prompt: Optional[str] = None,
    ) -> str: ...

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        system_prompt: Optional[str] = None,
    ) -> AsyncIterator[str]: ...

    async def analyze_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        question: str,
    ) -> str: ...


class GeminiProvider:
    def __init__(self, api_key: str):
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="GEMINI_API_KEY is not configured on the backend.",
            )
        from google import genai
        self.client = genai.Client(api_key=api_key)
        self.genai = genai

    def _build_contents(self, messages: list[dict[str, str]], system_prompt: Optional[str]) -> tuple[list[Any], Optional[str]]:
        contents = []
        for m in messages:
            role = "model" if m["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": m["content"]}]})
        return contents, system_prompt

    async def _call_with_retry(self, fn):
        for attempt in range(3):
            try:
                return await fn()
            except Exception as exc:
                msg = str(exc)
                if ("503" in msg or "UNAVAILABLE" in msg or "overloaded" in msg.lower()) and attempt < 2:
                    await asyncio.sleep(2)
                    continue
                raise

    async def generate_chat(self, messages: list[dict[str, str]], system_prompt: Optional[str] = None) -> str:
        contents, sys_inst = self._build_contents(messages, system_prompt)
        config = {"system_instruction": sys_inst} if sys_inst else None
        resp = await self._call_with_retry(
            lambda: self.client.aio.models.generate_content(
                model=settings.GEMINI_CHAT_MODEL,
                contents=contents,
                config=config,
            )
        )
        return resp.text or ""

    async def stream_chat(
        self, messages: list[dict[str, str]], system_prompt: Optional[str] = None
    ) -> AsyncIterator[str]:
        contents, sys_inst = self._build_contents(messages, system_prompt)
        config = {"system_instruction": sys_inst} if sys_inst else None
        stream = await self._call_with_retry(
            lambda: self.client.aio.models.generate_content_stream(
                model=settings.GEMINI_CHAT_MODEL,
                contents=contents,
                config=config,
            )
        )
        async for chunk in stream:
            if getattr(chunk, "text", None):
                yield chunk.text

    async def analyze_image(self, image_bytes: bytes, mime_type: str, question: str) -> str:
        from google.genai import types
        part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
        resp = await self._call_with_retry(
            lambda: self.client.aio.models.generate_content(
                model=settings.GEMINI_VISION_MODEL,
                contents=[part, question],
            )
        )
        return resp.text or ""


class OpenAIProvider:
    def __init__(self, api_key: str):
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OPENAI_API_KEY is not configured on the backend.",
            )
        from openai import AsyncOpenAI
        self.client = AsyncOpenAI(api_key=api_key)

    def _build_messages(self, messages: list[dict[str, str]], system_prompt: Optional[str]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if system_prompt:
            out.append({"role": "system", "content": system_prompt})
        for m in messages:
            out.append({"role": m["role"], "content": m["content"]})
        return out

    async def generate_chat(self, messages: list[dict[str, str]], system_prompt: Optional[str] = None) -> str:
        resp = await self.client.chat.completions.create(
            model=settings.OPENAI_CHAT_MODEL,
            messages=self._build_messages(messages, system_prompt),
        )
        return resp.choices[0].message.content or ""

    async def stream_chat(
        self, messages: list[dict[str, str]], system_prompt: Optional[str] = None
    ) -> AsyncIterator[str]:
        stream = await self.client.chat.completions.create(
            model=settings.OPENAI_CHAT_MODEL,
            messages=self._build_messages(messages, system_prompt),
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                yield delta

    async def analyze_image(self, image_bytes: bytes, mime_type: str, question: str) -> str:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        resp = await self.client.chat.completions.create(
            model=settings.OPENAI_VISION_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": question},
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                    ],
                }
            ],
        )
        return resp.choices[0].message.content or ""


class MockLLMProvider:
    """Deterministic offline provider for automated tests only."""

    async def generate_chat(self, messages: list[dict[str, str]], system_prompt: Optional[str] = None) -> str:
        last = messages[-1]["content"] if messages else ""
        if system_prompt and "CONTEXT" in system_prompt.upper():
            return f"Based on the retrieved document context: {last[:200]}"
        return f"AI Assistant response: {last[:200]}"

    async def stream_chat(
        self, messages: list[dict[str, str]], system_prompt: Optional[str] = None
    ) -> AsyncIterator[str]:
        text = await self.generate_chat(messages, system_prompt)
        for word in text.split(" "):
            yield word + " "

    async def analyze_image(self, image_bytes: bytes, mime_type: str, question: str) -> str:
        return f"Analyzed {mime_type} ({len(image_bytes)} bytes). Question: {question}"


def get_llm_provider() -> LLMProvider:
    provider = settings.LLM_PROVIDER.lower()
    if provider == "gemini":
        return GeminiProvider(settings.GEMINI_API_KEY)
    if provider == "openai":
        return OpenAIProvider(settings.OPENAI_API_KEY)
    if provider == "mock":
        return MockLLMProvider()
    raise HTTPException(status_code=500, detail=f"Unsupported LLM_PROVIDER: {provider}")
