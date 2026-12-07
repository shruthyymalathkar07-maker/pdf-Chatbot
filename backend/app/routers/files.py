from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.db_models import UploadedFile, User
from app.services.storage_service import build_storage_key, get_storage_backend

router = APIRouter(prefix="/files", tags=["Files"])
settings = get_settings()

ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}


@router.post("/upload-image")
async def upload_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="Only PNG, JPEG, WEBP, or GIF images are allowed.")

    data = await file.read()
    max_bytes = settings.MAX_IMAGE_SIZE_MB * 1024 * 1024
    if len(data) == 0 or len(data) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"Image size must be between 1 byte and {settings.MAX_IMAGE_SIZE_MB} MB.",
        )

    filename = file.filename or "image.png"
    key = build_storage_key(current_user.id, "image", filename)
    storage = get_storage_backend()
    await storage.put_bytes(key, data, content_type)

    rec = UploadedFile(
        user_id=current_user.id,
        original_filename=filename[:512],
        content_type=content_type,
        size_bytes=len(data),
        storage_key=key,
        file_kind="image",
    )
    db.add(rec)
    await db.commit()
    await db.refresh(rec)

    return {
        "file_id": rec.id,
        "filename": rec.original_filename,
        "content_type": rec.content_type,
        "size_bytes": rec.size_bytes,
        "url": f"/files/{rec.id}",
    }


@router.get("/{file_id}")
async def get_private_file(
    file_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Serve private user files only to the authenticated owner."""
    res = await db.execute(
        select(UploadedFile).where(
            UploadedFile.id == file_id,
            UploadedFile.user_id == current_user.id,
        )
    )
    rec = res.scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="File not found")

    storage = get_storage_backend()
    data = await storage.get_bytes(rec.storage_key)
    return Response(
        content=data,
        media_type=rec.content_type,
        headers={"Content-Disposition": f'inline; filename="{rec.original_filename}"'},
    )


@router.delete("/{file_id}")
async def delete_file(
    file_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(UploadedFile).where(
            UploadedFile.id == file_id,
            UploadedFile.user_id == current_user.id,
        )
    )
    rec = res.scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="File not found")

    storage = get_storage_backend()
    await storage.delete(rec.storage_key)
    await db.delete(rec)
    await db.commit()
    return {"deleted": True, "file_id": file_id}
