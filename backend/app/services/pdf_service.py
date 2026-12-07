import io
import re
from dataclasses import dataclass
from typing import Any

import fitz  # PyMuPDF
from PIL import Image

from app.core.config import get_settings

settings = get_settings()


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    used_ocr: bool = False


@dataclass
class TextChunk:
    chunk_index: int
    page_number: int
    content: str
    metadata: dict[str, Any]


def clean_extracted_text(raw: str) -> str:
    """Normalize whitespace, fix hyphenated line breaks, and preserve paragraph structure."""
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    # Fix words broken across lines with hyphens: "docu-\nment" -> "document"
    text = re.sub(r"([A-Za-z])-\n([A-Za-z])", r"\1\2", text)
    # Collapse excessive spaces/tabs on a line
    text = re.sub(r"[ \t]+", " ", text)
    # Collapse 3+ newlines into 2 newlines
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Remove isolated single-line page-number artifacts
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def extract_pdf_pages(pdf_bytes: bytes) -> tuple[list[ExtractedPage], dict[str, Any]]:
    """
    Extract text per page with PyMuPDF.
    Falls back to pytesseract OCR on pages that contain little/no selectable text (scanned PDFs).
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages: list[ExtractedPage] = []
    meta = {k: str(v) for k, v in (doc.metadata or {}).items() if v}

    for idx in range(len(doc)):
        text = clean_extracted_text(doc[idx].get_text("text") or "")
        if text:
            pages.append(ExtractedPage(page_number=idx + 1, text=text, used_ocr=False))

    # Only run OCR if the PDF has no selectable text at all (purely scanned PDF),
    # capped to keep 512MB hosts fast and within memory limits.
    if not pages:
        for idx in range(min(len(doc), 5)):
            try:
                import pytesseract
                pix = doc[idx].get_pixmap(dpi=110)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_text = clean_extracted_text(pytesseract.image_to_string(img) or "")
                if ocr_text:
                    pages.append(ExtractedPage(page_number=idx + 1, text=ocr_text, used_ocr=True))
            except Exception:
                pass

    meta["page_count"] = len(doc)
    doc.close()
    return pages, meta


def chunk_pages(
    pages: list[ExtractedPage],
    document_id: str,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[TextChunk]:
    """
    Split extracted pages into overlapping semantic chunks, respecting paragraph
    and sentence boundaries where possible while preserving page-level metadata.
    """
    size = chunk_size or settings.RAG_CHUNK_SIZE
    overlap = min(chunk_overlap or settings.RAG_CHUNK_OVERLAP, max(0, size // 2))

    chunks: list[TextChunk] = []
    chunk_idx = 0

    for page in pages:
        paragraphs = [p.strip() for p in page.text.split("\n\n") if p.strip()]
        buffer = ""

        for para in paragraphs:
            if len(buffer) + len(para) + 2 <= size:
                buffer = f"{buffer}\n\n{para}".strip() if buffer else para
            else:
                if buffer:
                    chunks.append(
                        TextChunk(
                            chunk_index=chunk_idx,
                            page_number=page.page_number,
                            content=buffer,
                            metadata={"document_id": document_id, "page": page.page_number, "ocr": page.used_ocr},
                        )
                    )
                    chunk_idx += 1
                    tail = buffer[-overlap:] if overlap > 0 else ""
                    buffer = f"{tail}\n\n{para}".strip() if tail else para
                else:
                    buffer = para

                # If a single paragraph still exceeds size, split on sentence boundaries
                while len(buffer) > size:
                    split_at = buffer.rfind(". ", 0, size)
                    if split_at < size // 3:
                        split_at = buffer.rfind(" ", 0, size)
                    if split_at < size // 3:
                        split_at = size
                    piece = buffer[: split_at + 1].strip()
                    chunks.append(
                        TextChunk(
                            chunk_index=chunk_idx,
                            page_number=page.page_number,
                            content=piece,
                            metadata={"document_id": document_id, "page": page.page_number, "ocr": page.used_ocr},
                        )
                    )
                    chunk_idx += 1
                    tail = piece[-overlap:] if overlap > 0 else ""
                    buffer = f"{tail} {buffer[split_at + 1:].strip()}".strip()

        if buffer:
            chunks.append(
                TextChunk(
                    chunk_index=chunk_idx,
                    page_number=page.page_number,
                    content=buffer,
                    metadata={"document_id": document_id, "page": page.page_number, "ocr": page.used_ocr},
                )
            )
            chunk_idx += 1

    return chunks
