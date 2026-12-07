import os
import uuid
from pathlib import Path
from typing import Protocol

import aiofiles
import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, status

from app.core.config import get_settings

settings = get_settings()


class StorageBackend(Protocol):
    async def put_bytes(self, key: str, data: bytes, content_type: str) -> str: ...
    async def get_bytes(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...


class LocalStorageBackend:
    def __init__(self, root_dir: str):
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, key: str) -> Path:
        safe_path = (self.root / key).resolve()
        if not str(safe_path).startswith(str(self.root)):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage key")
        return safe_path

    async def put_bytes(self, key: str, data: bytes, content_type: str) -> str:
        path = self._resolve_key(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        async with aiofiles.open(path, "wb") as f:
            await f.write(data)
        return key

    async def get_bytes(self, key: str) -> bytes:
        path = self._resolve_key(key)
        if not path.exists():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored file not found")
        async with aiofiles.open(path, "rb") as f:
            return await f.read()

    async def delete(self, key: str) -> None:
        path = self._resolve_key(key)
        if path.exists():
            os.remove(path)


class S3StorageBackend:
    def __init__(self):
        kwargs = {"region_name": settings.S3_REGION}
        if settings.S3_ENDPOINT_URL:
            kwargs["endpoint_url"] = settings.S3_ENDPOINT_URL
        if settings.S3_ACCESS_KEY_ID and settings.S3_SECRET_ACCESS_KEY:
            kwargs["aws_access_key_id"] = settings.S3_ACCESS_KEY_ID
            kwargs["aws_secret_access_key"] = settings.S3_SECRET_ACCESS_KEY
        self.client = boto3.client("s3", **kwargs)
        self.bucket = settings.S3_BUCKET_NAME

    async def put_bytes(self, key: str, data: bytes, content_type: str) -> str:
        try:
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
            return key
        except (BotoCoreError, ClientError) as exc:
            raise HTTPException(status_code=502, detail=f"Object storage upload failed: {exc}") from exc

    async def get_bytes(self, key: str) -> bytes:
        try:
            resp = self.client.get_object(Bucket=self.bucket, Key=key)
            return resp["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            raise HTTPException(status_code=404, detail="Stored file not found") from exc

    async def delete(self, key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except (BotoCoreError, ClientError):
            pass


def get_storage_backend() -> StorageBackend:
    if settings.STORAGE_BACKEND.lower() == "s3":
        return S3StorageBackend()
    return LocalStorageBackend(settings.LOCAL_STORAGE_PATH)


def build_storage_key(user_id: str, file_kind: str, filename: str) -> str:
    ext = Path(filename).suffix.lower()[:12]
    return f"users/{user_id}/{file_kind}/{uuid.uuid4()}{ext}"
