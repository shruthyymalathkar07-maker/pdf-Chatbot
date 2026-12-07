import math
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.db_models import Document, DocumentChunk, Embedding, UploadedFile
from app.schemas import CitationOut
from app.services.ai_provider import get_llm_provider
from app.services.embedding_service import get_embedding_provider
from app.services.pdf_service import chunk_pages, extract_pdf_pages
from app.services.storage_service import get_storage_backend

settings = get_settings()


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


async def ingest_pdf_document(db: AsyncSession, document: Document, uploaded_file: UploadedFile) -> Document:
    """
    Full RAG ingestion pipeline:
    uploading -> extracting_text -> processing -> generating_embeddings -> ready (or failed).
    """
    storage = get_storage_backend()
    try:
        document.status = "extracting_text"
        await db.commit()

        pdf_bytes = await storage.get_bytes(uploaded_file.storage_key)
        pages, meta = extract_pdf_pages(pdf_bytes)
        document.page_count = int(meta.get("page_count", len(pages)))
        document.metadata_json = meta

        if not pages:
            document.status = "failed"
            document.error_message = "No extractable text found in PDF (even after OCR check)."
            await db.commit()
            return document

        document.status = "processing"
        await db.commit()

        chunks = chunk_pages(pages, document_id=document.id)
        # Keep large/multi-page reports within free-tier per-minute embedding quotas
        if len(chunks) > 70:
            total_chars = sum(len(p.text) for p in pages)
            adaptive_size = max(settings.RAG_CHUNK_SIZE, (total_chars // 65) + 1)
            chunks = chunk_pages(
                pages,
                document_id=document.id,
                chunk_size=adaptive_size,
                chunk_overlap=min(200, adaptive_size // 6),
            )
        # If the PDF has >70 pages, merge adjacent chunks so total chunks <= 70
        if len(chunks) > 70:
            group_size = (len(chunks) + 69) // 70
            merged = []
            for idx, i in enumerate(range(0, len(chunks), group_size)):
                group = chunks[i : i + group_size]
                combined_text = "\n\n".join(
                    f"[Page {c.page_number}] {c.content}" for c in group
                )
                merged.append(
                    type(group[0])(
                        chunk_index=idx,
                        page_number=group[0].page_number,
                        content=combined_text,
                        metadata={
                            "document_id": document.id,
                            "page": group[0].page_number,
                            "pages": [c.page_number for c in group],
                        },
                    )
                )
            chunks = merged
        if not chunks:
            document.status = "failed"
            document.error_message = "Document produced zero text chunks."
            await db.commit()
            return document

        document.status = "generating_embeddings"
        await db.commit()

        embedder = get_embedding_provider()
        vectors = await embedder.embed_texts([c.content for c in chunks])

        for chunk, vec in zip(chunks, vectors):
            db_chunk = DocumentChunk(
                user_id=document.user_id,
                document_id=document.id,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                content=chunk.content,
                metadata_json=chunk.metadata,
            )
            db.add(db_chunk)
            await db.flush()

            db_emb = Embedding(
                user_id=document.user_id,
                document_id=document.id,
                chunk_id=db_chunk.id,
                model_name=embedder.model_name,
                vector=vec,
            )
            db.add(db_emb)

        document.status = "ready"
        await db.commit()
        await db.refresh(document)
        return document
    except Exception as exc:
        document.status = "failed"
        document.error_message = str(exc)[:1000]
        await db.commit()
        return document


async def retrieve_relevant_chunks(
    db: AsyncSession,
    user_id: str,
    query: str,
    document_ids: Optional[list[str]] = None,
    top_k: int | None = None,
) -> list[CitationOut]:
    citations, _full = await _retrieve_with_full_text(
        db=db, user_id=user_id, query=query, document_ids=document_ids, top_k=top_k
    )
    return citations


async def _retrieve_with_full_text(
    db: AsyncSession,
    user_id: str,
    query: str,
    document_ids: Optional[list[str]] = None,
    top_k: int | None = None,
) -> tuple[list[CitationOut], list[str]]:
    """
    Retrieve top-k relevant chunks strictly isolated to `user_id`.
    Uses native pgvector cosine_distance on PostgreSQL and Python cosine similarity on SQLite.
    Applies lightweight lexical overlap reranking for higher precision.
    """
    k = top_k or settings.RAG_TOP_K
    embedder = get_embedding_provider()
    query_vec = (await embedder.embed_texts([query]))[0]

    try:
        dialect_name = db.get_bind().dialect.name
    except Exception:
        dialect_name = "sqlite"

    candidates: list[tuple[DocumentChunk, Document, float]] = []

    if dialect_name == "postgresql":
        distance_col = Embedding.vector.cosine_distance(query_vec).label("distance")
        stmt = (
            select(DocumentChunk, Document, distance_col)
            .join(Embedding, Embedding.chunk_id == DocumentChunk.id)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.user_id == user_id,
                Document.user_id == user_id,
                Document.status == "ready",
            )
        )
        if document_ids:
            stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))
        stmt = stmt.order_by(distance_col).limit(k * 3)
        res = await db.execute(stmt)
        for chunk, doc, dist in res.all():
            sim = max(0.0, 1.0 - float(dist))
            candidates.append((chunk, doc, sim))
    else:
        stmt = (
            select(DocumentChunk, Document, Embedding)
            .join(Embedding, Embedding.chunk_id == DocumentChunk.id)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.user_id == user_id,
                Document.user_id == user_id,
                Document.status == "ready",
            )
        )
        if document_ids:
            stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))
        res = await db.execute(stmt)
        for chunk, doc, emb in res.all():
            sim = _cosine_similarity(query_vec, list(emb.vector))
            candidates.append((chunk, doc, sim))

    # Lightweight lexical boost reranking
    q_terms = {w.strip(".,?!:;()[]\"'").lower() for w in query.split() if len(w) > 2}
    reranked: list[tuple[DocumentChunk, Document, float]] = []
    for chunk, doc, sim in candidates:
        c_lower = chunk.content.lower()
        overlap = sum(1 for t in q_terms if t in c_lower)
        lexical_bonus = min(0.25, overlap * 0.04)
        reranked.append((chunk, doc, sim + lexical_bonus))

    reranked.sort(key=lambda item: item[2], reverse=True)
    top = reranked[:k]

    citations = [
        CitationOut(
            document_id=doc.id,
            document_title=doc.title,
            page_number=chunk.page_number,
            excerpt=chunk.content[:320],
            score=round(score, 4),
        )
        for chunk, doc, score in top
    ]
    full_texts = [chunk.content[:2000] for chunk, _doc, _score in top]
    return citations, full_texts


STYLE_INSTRUCTIONS = {
    "standard": "Provide a clear, accurate answer grounded in the retrieved PDF excerpts.",
    "simple": "Explain the concepts in simple, beginner-friendly language using the PDF excerpts.",
    "exam": "Structure the answer like a comprehensive university semester-exam response with headings, key points, and examples from the PDF.",
    "notes": "Format the response as concise, well-organized revision notes with bullet points and key takeaways.",
    "summary": "Summarize the relevant chapter or section clearly using key points from the PDF.",
}


async def answer_rag_question(
    db: AsyncSession,
    user_id: str,
    question: str,
    document_ids: Optional[list[str]] = None,
    style: str = "standard",
) -> tuple[str, bool, list[CitationOut]]:
    citations, full_texts = await _retrieve_with_full_text(
        db, user_id=user_id, query=question, document_ids=document_ids
    )
    llm = get_llm_provider()

    if not citations:
        prompt = (
            "The user asked a question about their uploaded PDF documents, but no matching "
            "document passages were found. Clearly state that the uploaded document(s) do not "
            "contain enough information to answer this question, and do not invent document facts."
        )
        answer = await llm.generate_chat(
            messages=[{"role": "user", "content": question}],
            system_prompt=prompt,
        )
        return answer, False, []

    context_blocks = []
    for i, (c, full_txt) in enumerate(zip(citations, full_texts), start=1):
        context_blocks.append(
            f"[Source {i} | Document: {c.document_title} | Page {c.page_number}]\n{full_txt}"
        )
    context_text = "\n\n---\n\n".join(context_blocks)
    style_hint = STYLE_INSTRUCTIONS.get(style, STYLE_INSTRUCTIONS["standard"])

    system_prompt = (
        "You are a precise PDF Research Assistant.\n"
        f"{style_hint}\n"
        "Rules:\n"
        "1. Answer primarily using the provided CONTEXT excerpts and cite page numbers like (Page X).\n"
        "2. Clearly distinguish between information grounded in the document and any general AI knowledge.\n"
        "3. If the CONTEXT does not contain enough information to answer part of the question, explicitly say so and never invent document facts.\n\n"
        f"CONTEXT:\n{context_text}"
    )

    answer = await llm.generate_chat(
        messages=[{"role": "user", "content": question}],
        system_prompt=system_prompt,
    )
    return answer, True, citations
