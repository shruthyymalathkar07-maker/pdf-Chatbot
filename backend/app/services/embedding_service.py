import asyncio
import hashlib
import math
from functools import lru_cache
from typing import Protocol

from fastapi import HTTPException

from app.core.config import get_settings

settings = get_settings()


class EmbeddingProvider(Protocol):
    model_name: str
    async def embed_texts(self, texts: list[str]) -> list[list[float]]: ...


class SentenceTransformerEmbeddingProvider:
    def __init__(self, model_name: str):
        self.model_name = model_name
        from sentence_transformers import SentenceTransformer
        self._model = SentenceTransformer(model_name)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(texts, normalize_embeddings=True)
        return [v.tolist() for v in vectors]


class GeminiEmbeddingProvider:
    def __init__(self, api_key: str, model_name: str):
        if not api_key:
            raise HTTPException(status_code=503, detail="GEMINI_API_KEY not configured for embeddings.")
        from google import genai
        self.client = genai.Client(api_key=api_key)
        self.model_name = model_name

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        from google.genai import types
        out: list[list[float]] = []
        config = types.EmbedContentConfig(output_dimensionality=settings.EMBEDDING_DIMENSION)
        batch_size = 25
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            for attempt in range(3):
                try:
                    resp = await self.client.aio.models.embed_content(
                        model=self.model_name,
                        contents=batch,
                        config=config,
                    )
                    for emb in resp.embeddings:
                        out.append(list(emb.values))
                    break
                except Exception as exc:
                    if ("429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc)) and attempt < 2:
                        await asyncio.sleep(25)
                        continue
                    raise
        return out


class OpenAIEmbeddingProvider:
    def __init__(self, api_key: str, model_name: str):
        if not api_key:
            raise HTTPException(status_code=503, detail="OPENAI_API_KEY not configured for embeddings.")
        from openai import AsyncOpenAI
        self.client = AsyncOpenAI(api_key=api_key)
        self.model_name = model_name

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        resp = await self.client.embeddings.create(model=self.model_name, input=texts)
        return [item.embedding for item in resp.data]


class MockEmbeddingProvider:
    """Deterministic unit-normalized vector generator for offline tests."""

    def __init__(self, dim: int = 384):
        self.dim = dim
        self.model_name = "mock-embedding-v1"

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = [t.strip(".,!?:;()[]{}\"'").lower() for t in text.split() if t.strip()]
        if not tokens:
            vec[0] = 1.0
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if (digest[4] % 2 == 0) else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    provider = settings.EMBEDDING_PROVIDER.lower()
    if provider == "sentence_transformers":
        return SentenceTransformerEmbeddingProvider(settings.SENTENCE_TRANSFORMER_MODEL)
    if provider == "gemini":
        return GeminiEmbeddingProvider(settings.GEMINI_API_KEY, settings.GEMINI_EMBEDDING_MODEL)
    if provider == "openai":
        return OpenAIEmbeddingProvider(settings.OPENAI_API_KEY, settings.OPENAI_EMBEDDING_MODEL)
    if provider == "mock":
        return MockEmbeddingProvider(settings.EMBEDDING_DIMENSION)
    raise HTTPException(status_code=500, detail=f"Unsupported EMBEDDING_PROVIDER: {provider}")
