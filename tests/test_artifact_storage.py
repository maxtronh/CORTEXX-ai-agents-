from __future__ import annotations

from pathlib import Path

import pytest
from botocore.exceptions import ClientError

from cortexx_core.artifact_storage import LocalArtifactStorage, S3ArtifactStorage


class FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, dict]] = {}

    def upload_file(self, filename: str, bucket: str, key: str, ExtraArgs: dict) -> None:
        self.objects[(bucket, key)] = (Path(filename).read_bytes(), ExtraArgs)

    def download_file(self, bucket: str, key: str, filename: str) -> None:
        stored = self.objects.get((bucket, key))
        if stored is None:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        Path(filename).write_bytes(stored[0])

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        self.objects.pop((Bucket, Key), None)


@pytest.mark.asyncio
async def test_local_artifact_storage_round_trip_and_key_validation(tmp_path):
    source = tmp_path / "source.bin"
    source.write_bytes(b"local artifact")
    storage = LocalArtifactStorage(tmp_path / "store")

    await storage.put_file("artifact-123", source, content_type="application/octet-stream", sha256="a" * 64)
    materialized = await storage.materialize("artifact-123")
    assert materialized is not None
    assert materialized.cleanup_after_use is False
    assert materialized.path.read_bytes() == b"local artifact"

    await storage.delete("artifact-123")
    assert await storage.materialize("artifact-123") is None
    with pytest.raises(ValueError):
        await storage.materialize("../outside")


@pytest.mark.asyncio
async def test_s3_artifact_storage_uses_private_metadata_and_cleans_materialized_files(tmp_path, monkeypatch):
    import boto3

    fake = FakeS3Client()
    monkeypatch.setattr(boto3, "client", lambda service, **kwargs: fake)
    source = tmp_path / "source.bin"
    source.write_bytes(b"s3 artifact")

    storage = S3ArtifactStorage(
        bucket="timelore-private",
        region="us-east-1",
        endpoint_url="https://objects.example.test",
        prefix="private/artifacts",
    )
    await storage.put_file(
        "artifact-456",
        source,
        content_type="application/octet-stream",
        sha256="b" * 64,
    )

    stored, options = fake.objects[("timelore-private", "private/artifacts/artifact-456")]
    assert stored == b"s3 artifact"
    assert options["Metadata"] == {"sha256": "b" * 64}
    assert options["ServerSideEncryption"] == "AES256"
    assert "ACL" not in options

    materialized = await storage.materialize("artifact-456")
    assert materialized is not None
    assert materialized.cleanup_after_use is True
    assert materialized.path.read_bytes() == b"s3 artifact"
    materialized.path.unlink()

    await storage.delete("artifact-456")
    assert await storage.materialize("artifact-456") is None
    with pytest.raises(ValueError):
        await storage.put_file("../escape", source, content_type="text/plain", sha256="c" * 64)
