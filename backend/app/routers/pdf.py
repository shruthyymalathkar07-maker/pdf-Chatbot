from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.db_models import Document, UploadedFile, User
from app.schemas import DocumentOut
from app.services.rag_service import ingest_pdf_document
from app.services.storage_service import build_storage_key, get_storage_backend

router = APIRouter(prefix="/pdf", tags=["PDF"])
settings = get_settings()


@router.post("/upload", response_model=DocumentOut, status_code=201)
async def upload_pdf(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    filename = file.filename or "document.pdf"
    content_type = (file.content_type or "").lower()
    if not (filename.lower().endswith(".pdf") or content_type == "application/pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    data = await file.read()
    max_bytes = settings.MAX_PDF_SIZE_MB * 1024 * 1024
    if len(data) == 0 or len(data) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"PDF size must be between 1 byte and {settings.MAX_PDF_SIZE_MB} MB.",
        )
    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Invalid PDF file header.")

    storage_key = build_storage_key(current_user.id, "pdf", filename)
    storage = get_storage_backend()
    await storage.put_bytes(storage_key, data, "application/pdf")

    uploaded = UploadedFile(
        user_id=current_user.id,
        original_filename=filename[:512],
        content_type="application/pdf",
        size_bytes=len(data),
        storage_key=storage_key,
        file_kind="pdf",
    )
    db.add(uploaded)
    await db.flush()

    doc = Document(
        user_id=current_user.id,
        file_id=uploaded.id,
        title=filename[:512],
        status="uploading",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    # Run full RAG ingestion pipeline (extract -> clean -> chunk -> embed -> pgvector)
    doc = await ingest_pdf_document(db, doc, uploaded)
    return doc


@router.get("", response_model=list[DocumentOut])
async def list_pdfs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Document)
        .where(Document.user_id == current_user.id)
        .order_by(desc(Document.created_at))
    )
    return list(res.scalars().all())


@router.get("/{document_id}", response_model=DocumentOut)
async def get_pdf_status(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == current_user.id,
        )
    )
    doc = res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.delete("/{document_id}")
async def delete_pdf(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == current_user.id,
        )
    )
    doc = res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    file_res = await db.execute(
        select(UploadedFile).where(
            UploadedFile.id == doc.file_id,
            UploadedFile.user_id == current_user.id,
        )
    )
    uploaded = file_res.scalar_one_or_none()
    if uploaded:
        storage = get_storage_backend()
        await storage.delete(uploaded.storage_key)
        await db.delete(uploaded)

    await db.delete(doc)
    await db.commit()
    return {"deleted": True, "document_id": document_id}
