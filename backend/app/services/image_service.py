import asyncio
import base64
import io
from typing import Tuple
from urllib.parse import quote

import httpx
from fastapi import HTTPException, status
from PIL import Image, ImageDraw

from app.core.config import get_settings

settings = get_settings()


async def generate_image_bytes(prompt: str) -> Tuple[bytes, str, str, str]:
    """
    Returns (image_bytes, mime_type, provider_name, model_name).
    Provider-independent wrapper supporting Pollinations (free), Gemini, OpenAI, and Mock (tests).
    """
    provider = settings.IMAGE_PROVIDER.lower()

    if provider == "pollinations":
        encoded = quote(prompt.strip())
        headers = {}
        if settings.POLLINATIONS_API_KEY:
            headers["Authorization"] = f"Bearer {settings.POLLINATIONS_API_KEY}"

        urls = [
            f"https://gen.pollinations.ai/image/{encoded}?model=flux&width=1024&height=1024",
            f"https://image.pollinations.ai/prompt/{encoded}?width=1024&height=1024&nologo=true",
        ]
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
            for url in urls:
                try:
                    resp = await client.get(url, headers=headers)
                    if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image/"):
                        return resp.content, resp.headers["content-type"].split(";")[0], "pollinations", "flux"
                except Exception:
                    pass

            # Free fallback: AI Horde (anonymous community GPU cluster, no key/card required)
            try:
                horde_resp = await client.post(
                    "https://stablehorde.net/api/v2/generate/async",
                    headers={"apikey": "0000000000", "Client-Agent": "DeskmateAI:1.0"},
                    json={
                        "prompt": prompt.strip(),
                        "params": {"width": 512, "height": 512, "steps": 20},
                    },
                )
                if horde_resp.status_code == 202:
                    job_id = horde_resp.json().get("id")
                    if job_id:
                        for _ in range(20):
                            await asyncio.sleep(2)
                            chk = await client.get(
                                f"https://stablehorde.net/api/v2/generate/check/{job_id}",
                                headers={"Client-Agent": "DeskmateAI:1.0"},
                            )
                            if chk.status_code == 200 and chk.json().get("done"):
                                st = await client.get(
                                    f"https://stablehorde.net/api/v2/generate/status/{job_id}",
                                    headers={"Client-Agent": "DeskmateAI:1.0"},
                                )
                                gens = st.json().get("generations") or []
                                if gens and gens[0].get("img"):
                                    img_val = gens[0]["img"]
                                    if img_val.startswith("http"):
                                        img_dl = await client.get(img_val)
                                        if img_dl.status_code == 200:
                                            return img_dl.content, "image/webp", "aihorde", "stable-diffusion"
                                    else:
                                        return base64.b64decode(img_val), "image/webp", "aihorde", "stable-diffusion"
                                break
            except Exception:
                pass

        raise HTTPException(
            status_code=502,
            detail="Free image generators are busy right now. Please try again in a moment (or add a free POLLINATIONS_API_KEY from enter.pollinations.ai).",
        )

    if provider == "gemini":
        if not settings.GEMINI_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="GEMINI_API_KEY is required for Gemini image generation.",
            )
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        if settings.GEMINI_IMAGE_MODEL.startswith("imagen-"):
            result = await client.aio.models.generate_images(
                model=settings.GEMINI_IMAGE_MODEL,
                prompt=prompt,
                config=types.GenerateImagesConfig(number_of_images=1, output_mime_type="image/png"),
            )
            if not result.generated_images:
                raise HTTPException(status_code=502, detail="Image generation provider returned no image.")
            img_bytes = result.generated_images[0].image.image_bytes
            return img_bytes, "image/png", "gemini", settings.GEMINI_IMAGE_MODEL

        candidates = [
            settings.GEMINI_IMAGE_MODEL,
            "gemini-2.5-flash-image",
            "gemini-3.1-flash-image-preview",
            "gemini-2.0-flash-exp-image-generation",
        ]
        seen = set()
        models_to_try = [m for m in candidates if not (m in seen or seen.add(m))]
        last_exc: Exception | None = None
        for model_name in models_to_try:
            try:
                resp = await client.aio.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
                )
                for cand in resp.candidates or []:
                    for p in cand.content.parts or []:
                        if getattr(p, "inline_data", None) and p.inline_data.data:
                            return (
                                p.inline_data.data,
                                p.inline_data.mime_type or "image/png",
                                "gemini",
                                model_name,
                            )
            except Exception as exc:
                last_exc = exc
                if "404" in str(exc) or "NOT_FOUND" in str(exc):
                    continue
                raise
        raise HTTPException(
            status_code=502,
            detail=f"Image generation failed: {last_exc or 'No image returned by Gemini.'}",
        )

    if provider == "openai":
        if not settings.OPENAI_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OPENAI_API_KEY is required for OpenAI image generation.",
            )
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        resp = await client.images.generate(
            model=settings.OPENAI_IMAGE_MODEL,
            prompt=prompt,
            size="1024x1024",
        )
        b64 = resp.data[0].b64_json
        if not b64:
            raise HTTPException(status_code=502, detail="OpenAI image generation returned no image data.")
        return base64.b64decode(b64), "image/png", "openai", settings.OPENAI_IMAGE_MODEL

    if provider == "mock":
        img = Image.new("RGB", (512, 512), color=(21, 20, 25))
        draw = ImageDraw.Draw(img)
        draw.ellipse([96, 96, 416, 416], outline=(169, 154, 229), width=6)
        draw.ellipse([140, 140, 372, 372], outline=(145, 181, 210), width=4)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue(), "image/png", "mock", "mock-image-v1"

    raise HTTPException(status_code=500, detail=f"Unsupported IMAGE_PROVIDER: {provider}")


async def edit_image_bytes(
    source_bytes: bytes,
    source_mime: str,
    instruction: str,
) -> Tuple[bytes, str, str]:
    """
    Returns (edited_image_bytes, mime_type, provider_name).
    """
    provider = settings.IMAGE_PROVIDER.lower()
    if provider == "pollinations":
        provider = "gemini" if settings.GEMINI_API_KEY else ("openai" if settings.OPENAI_API_KEY else "pollinations")

    if provider == "pollinations":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Image editing requires GEMINI_API_KEY (with billing) or OPENAI_API_KEY.",
        )

    if provider == "gemini":
        if not settings.GEMINI_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="GEMINI_API_KEY is required for Gemini image editing.",
            )
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        part = types.Part.from_bytes(data=source_bytes, mime_type=source_mime)
        resp = await client.aio.models.generate_content(
            model=settings.GEMINI_IMAGE_EDIT_MODEL,
            contents=[part, f"Edit this image according to the instruction: {instruction}"],
            config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
        )
        for cand in resp.candidates or []:
            for p in cand.content.parts or []:
                if getattr(p, "inline_data", None) and p.inline_data.data:
                    return p.inline_data.data, p.inline_data.mime_type or "image/png", "gemini"
        raise HTTPException(status_code=502, detail="Image editing provider did not return an edited image.")

    if provider == "openai":
        if not settings.OPENAI_API_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OPENAI_API_KEY is required for OpenAI image editing.",
            )
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        resp = await client.images.edit(
            model=settings.OPENAI_IMAGE_MODEL,
            image=("source.png", source_bytes, source_mime),
            prompt=instruction,
        )
        b64 = resp.data[0].b64_json
        if not b64:
            raise HTTPException(status_code=502, detail="OpenAI image edit returned no image data.")
        return base64.b64decode(b64), "image/png", "openai"

    if provider == "mock":
        img = Image.open(io.BytesIO(source_bytes)).convert("RGB")
        draw = ImageDraw.Draw(img)
        draw.rectangle([20, 20, 140, 70], fill=(145, 181, 210))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue(), "image/png", "mock"

    raise HTTPException(status_code=500, detail=f"Unsupported IMAGE_PROVIDER: {provider}")
