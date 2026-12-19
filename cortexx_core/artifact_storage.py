from __future__ import annotations

import asyncio
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from botocore.exceptions import ClientError


def _validate_storage_key(storage_key: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", storage_key or ""):
        raise ValueError("Invalid artifact storage key")
    return storage_key


@dataclass(frozen=True)
class MaterializedArtifact:
    path: Path
    cleanup_after_use: bool


class ArtifactStorage(Protocol):
    async def put_file(
        self, storage_key: str, source_path: Path, *, content_type: str, sha256: str,
    ) -> None: ...

    async def materialize(self, storage_key: str) -> MaterializedArtifact | None: ...

    async def delete(self, storage_key: str) -> None: ...


class LocalArtifactStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _path(self, storage_key: str) -> Path:
        _validate_storage_key(storage_key)
        candidate = (self.root / storage_key).resolve()
        if candidate.parent != self.root:
            raise ValueError("Invalid artifact storage key")
        return candidate

    async def put_file(
        self, storage_key: str, source_path: Path, *, content_type: str, sha256: str,
    ) -> None:
        destination = self._path(storage_key)
        await asyncio.to_thread(destination.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(shutil.copyfile, source_path, destination)

    async def materialize(self, storage_key: str) -> MaterializedArtifact | None:
        path = self._path(storage_key)
        exists = await asyncio.to_thread(path.is_file)
        return MaterializedArtifact(path=path, cleanup_after_use=False) if exists else None

    async def delete(self, storage_key: str) -> None:
        await asyncio.to_thread(self._path(storage_key).unlink, missing_ok=True)


class S3ArtifactStorage:
    """Private S3/S3-compatible object storage; no public ACL is ever assigned."""

    def __init__(
        self,
        *,
        bucket: str,
        region: str,
        endpoint_url: str | None = None,
        prefix: str = "artifacts",
        server_side_encryption: str | None = "AES256",
    ) -> None:
        if not bucket or len(bucket) > 255:
            raise ValueError("ARTIFACT_S3_BUCKET must be configured")
        if not region:
            raise ValueError("ARTIFACT_S3_REGION must be configured")
        import boto3

        self.bucket = bucket
        self.prefix = prefix.strip("/")
        if any(part in {".", ".."} for part in self.prefix.split("/") if part):
            raise ValueError("Invalid S3 artifact prefix")
        self.server_side_encryption = server_side_encryption or None
        client_options: dict[str, object] = {
            "region_name": region,
            "endpoint_url": endpoint_url,
        }
        access_key = os.getenv("ARTIFACT_S3_ACCESS_KEY_ID", "")
        secret_key = os.getenv("ARTIFACT_S3_SECRET_ACCESS_KEY", "")
        session_token = os.getenv("ARTIFACT_S3_SESSION_TOKEN", "")
        if access_key and secret_key:
            client_options["aws_access_key_id"] = access_key
            client_options["aws_secret_access_key"] = secret_key
            if session_token:
                client_options["aws_session_token"] = session_token
        self.client = boto3.client("s3", **client_options)

    def _key(self, storage_key: str) -> str:
        _validate_storage_key(storage_key)
        return f"{self.prefix}/{storage_key}" if self.prefix else storage_key

    async def put_file(
        self, storage_key: str, source_path: Path, *, content_type: str, sha256: str,
    ) -> None:
        extra_args: dict[str, object] = {
            "ContentType": content_type,
            "Metadata": {"sha256": sha256},
        }
        if self.server_side_encryption:
            extra_args["ServerSideEncryption"] = self.server_side_encryption
        await asyncio.to_thread(
            self.client.upload_file,
            str(source_path),
            self.bucket,
            self._key(storage_key),
            ExtraArgs=extra_args,
        )

    async def materialize(self, storage_key: str) -> MaterializedArtifact | None:
        handle = tempfile.NamedTemporaryFile(prefix="timelore-artifact-", suffix=".bin", delete=False)
        path = Path(handle.name)
        handle.close()
        try:
            await asyncio.to_thread(self.client.download_file, self.bucket, self._key(storage_key), str(path))
            return MaterializedArtifact(path=path, cleanup_after_use=True)
        except ClientError as exc:
            await asyncio.to_thread(path.unlink, missing_ok=True)
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                return None
            raise
        except Exception:
            await asyncio.to_thread(path.unlink, missing_ok=True)
            raise

    async def delete(self, storage_key: str) -> None:
        await asyncio.to_thread(self.client.delete_object, Bucket=self.bucket, Key=self._key(storage_key))


_S3_STORAGE: S3ArtifactStorage | None = None


def get_artifact_storage(local_root: Path) -> ArtifactStorage:
    global _S3_STORAGE
    backend = os.getenv("ARTIFACT_STORAGE_BACKEND", "local").strip().lower()
    if backend == "local":
        return LocalArtifactStorage(local_root)
    if backend == "s3":
        if _S3_STORAGE is None:
            _S3_STORAGE = S3ArtifactStorage(
                bucket=os.getenv("ARTIFACT_S3_BUCKET", ""),
                region=os.getenv("ARTIFACT_S3_REGION", "us-east-1"),
                endpoint_url=os.getenv("ARTIFACT_S3_ENDPOINT_URL") or None,
                prefix=os.getenv("ARTIFACT_S3_PREFIX", "artifacts"),
                server_side_encryption=os.getenv("ARTIFACT_S3_SERVER_SIDE_ENCRYPTION", "AES256"),
            )
        return _S3_STORAGE
    raise ValueError("ARTIFACT_STORAGE_BACKEND must be 'local' or 's3'")
