from pathlib import Path
from typing import Protocol, cast

from app.core.errors import AppError


class StorageBackend(Protocol):
    def save(self, key: str, data: bytes) -> str: ...
    def read(self, storage_path: str) -> bytes: ...
    def delete(self, storage_path: str) -> None: ...


class LocalDiskStorage:
    def __init__(self, base_dir: str) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, path: str) -> Path:
        target = Path(path)
        if not target.is_absolute():
            target = self.base_dir / target
        resolved = target.resolve()
        if resolved != self.base_dir and self.base_dir not in resolved.parents:
            raise AppError("invalid_storage_path", "The document storage path is invalid.", 422)
        return resolved

    def save(self, key: str, data: bytes) -> str:
        target = self._safe_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return str(target)

    def read(self, storage_path: str) -> bytes:
        return self._safe_path(storage_path).read_bytes()

    def delete(self, storage_path: str) -> None:
        p = self._safe_path(storage_path)
        if p.exists():
            p.unlink()


class S3Storage:
    """Private object storage backend; callers receive bytes, never public object URLs."""

    def __init__(self, bucket: str, region: str = "", prefix: str = "", endpoint_url: str = "") -> None:
        if not bucket.strip():
            raise AppError("storage_not_configured", "Object storage bucket is not configured.", 503)
        try:
            import boto3
        except ImportError as exc:
            raise AppError("storage_not_configured", "boto3 is required for object storage.", 503) from exc
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self.client = boto3.client("s3", region_name=region or None, endpoint_url=endpoint_url or None)

    def _key(self, key: str) -> str:
        clean = "/".join(part for part in key.replace("\\", "/").split("/") if part not in {"", "."})
        if any(part == ".." for part in clean.split("/")) or key.replace("\\", "/").startswith("/"):
            raise AppError("invalid_storage_path", "The document storage path is invalid.", 422)
        if self.prefix and (clean == self.prefix or clean.startswith(f"{self.prefix}/")):
            return clean
        return f"{self.prefix}/{clean}" if self.prefix else clean

    def save(self, key: str, data: bytes) -> str:
        object_key = self._key(key)
        self.client.put_object(Bucket=self.bucket, Key=object_key, Body=data, ServerSideEncryption="AES256")
        return object_key

    def read(self, storage_path: str) -> bytes:
        obj = self.client.get_object(Bucket=self.bucket, Key=self._key(storage_path))
        return cast(bytes, obj["Body"].read())

    def delete(self, storage_path: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._key(storage_path))
