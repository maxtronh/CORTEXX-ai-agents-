from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import mimetypes
import os
import re
import tempfile
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from cortexx_core.api_auth import authenticated_user
from cortexx_core.job_api import get_session
from cortexx_core.artifact_storage import get_artifact_storage
from cortexx_core.persistence.postgres import Artifact, ProjectRepository, utcnow

router = APIRouter(prefix="/api/artifacts", tags=["artifacts"])

MAX_UPLOAD_BYTES = int(os.getenv("ARTIFACT_MAX_UPLOAD_BYTES", str(25 * 1024 * 1024)))
MAX_EXTRACT_CHARS = int(os.getenv("ARTIFACT_MAX_EXTRACT_CHARS", str(2 * 1024 * 1024)))
ALLOWED_EXTENSIONS = {
    ".csv", ".json", ".txt", ".md", ".sql", ".pdf", ".docx", ".xlsx", ".pptx",
}
STORAGE_ROOT = Path(os.getenv("ARTIFACT_STORAGE_DIR", "./data/artifacts")).resolve()


class ArtifactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    owner_id: str
    filename: str
    media_type: str
    size_bytes: int
    sha256: str
    created_at: object


class ExtractionResponse(BaseModel):
    artifact_id: str
    filename: str
    format: str
    text: str
    truncated: bool


def _safe_filename(name: str) -> str:
    leaf = Path(name.replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", leaf).strip(" .")
    return cleaned[:240] or "upload"


async def _extract(path: Path, extension: str) -> str:
    def read_content() -> str:
        if extension in {".txt", ".md", ".sql"}:
            return path.read_text(encoding="utf-8-sig", errors="replace")
        if extension == ".json":
            value = json.loads(path.read_text(encoding="utf-8-sig"))
            return json.dumps(value, ensure_ascii=False, indent=2)
        if extension == ".csv":
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.reader(stream))
            return "\n".join("\t".join(row) for row in rows)
        if extension == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)
        if extension == ".docx":
            from docx import Document
            document = Document(str(path))
            return "\n".join(paragraph.text for paragraph in document.paragraphs)
        if extension == ".xlsx":
            from openpyxl import load_workbook
            workbook = load_workbook(path, read_only=True, data_only=True)
            try:
                parts = []
                for sheet in workbook.worksheets:
                    parts.append(f"[Sheet: {sheet.title}]")
                    for row in sheet.iter_rows(values_only=True):
                        parts.append("\t".join("" if value is None else str(value) for value in row))
                return "\n".join(parts)
            finally:
                workbook.close()
        if extension == ".pptx":
            from pptx import Presentation
            presentation = Presentation(str(path))
            parts = []
            for index, slide in enumerate(presentation.slides, start=1):
                parts.append(f"[Slide {index}]")
                for shape in slide.shapes:
                    if getattr(shape, "has_text_frame", False):
                        parts.append(shape.text)
            return "\n".join(parts)
        raise ValueError("Unsupported extraction format")

    return await asyncio.to_thread(read_content)


@router.post("", response_model=ArtifactResponse, status_code=status.HTTP_201_CREATED)
async def upload_artifact(
    project_id: str = Form(..., min_length=1, max_length=36),
    file: UploadFile = File(...),
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    project = await ProjectRepository(session).get_owned(project_id=project_id, owner_id=owner_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    filename = _safe_filename(file.filename or "upload")
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported file format")

    artifact_id = str(uuid4())
    storage_key = artifact_id
    digest = hashlib.sha256()
    size = 0
    staged = tempfile.NamedTemporaryFile(prefix="timelore-upload-", suffix=".tmp", delete=False)
    staged_path = Path(staged.name)
    stored = False
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    try:
        with staged:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="File exceeds upload size limit")
                digest.update(chunk)
                await asyncio.to_thread(staged.write, chunk)
        if size == 0:
            raise HTTPException(status_code=422, detail="Empty files are not accepted")
        try:
            storage = get_artifact_storage(STORAGE_ROOT)
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=503, detail="Artifact storage is not configured") from exc
        await storage.put_file(
            storage_key, staged_path, content_type=media_type, sha256=digest.hexdigest(),
        )
        stored = True
        artifact = Artifact(
            id=artifact_id,
            project_id=project_id,
            owner_id=owner_id,
            filename=filename,
            media_type=media_type,
            size_bytes=size,
            sha256=digest.hexdigest(),
            storage_key=storage_key,
        )
        session.add(artifact)
        await session.commit()
        await session.refresh(artifact)
        return artifact
    except Exception:
        if stored:
            try:
                await get_artifact_storage(STORAGE_ROOT).delete(storage_key)
            except Exception:
                pass
        raise
    finally:
        await asyncio.to_thread(staged_path.unlink, missing_ok=True)
        await file.close()


async def _owned_artifact(artifact_id: str, owner_id: str, session) -> Artifact:
    result = await session.execute(
        select(Artifact).where(Artifact.id == artifact_id, Artifact.owner_id == owner_id)
    )
    artifact = result.scalar_one_or_none()
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found")
    return artifact


@router.get("", response_model=list[ArtifactResponse])
async def list_artifacts(
    project_id: str | None = None,
    limit: int = 50,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    query = select(Artifact).where(Artifact.owner_id == owner_id)
    if project_id:
        query = query.where(Artifact.project_id == project_id)
    result = await session.execute(query.order_by(Artifact.created_at.desc()).limit(min(max(limit, 1), 100)))
    return result.scalars().all()


@router.get("/{artifact_id}", response_model=ArtifactResponse)
async def get_artifact(
    artifact_id: str,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    return await _owned_artifact(artifact_id, owner_id, session)


@router.get("/{artifact_id}/download")
async def download_artifact(
    artifact_id: str,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    artifact = await _owned_artifact(artifact_id, owner_id, session)
    try:
        materialized = await get_artifact_storage(STORAGE_ROOT).materialize(artifact.storage_key)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Artifact storage is temporarily unavailable") from exc
    if materialized is None:
        raise HTTPException(status_code=410, detail="Artifact content is no longer available")
    background = (
        BackgroundTask(materialized.path.unlink, missing_ok=True)
        if materialized.cleanup_after_use else None
    )
    return FileResponse(
        materialized.path,
        media_type=artifact.media_type,
        filename=artifact.filename,
        background=background,
    )


@router.get("/{artifact_id}/extract", response_model=ExtractionResponse)
async def extract_artifact(
    artifact_id: str,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    artifact = await _owned_artifact(artifact_id, owner_id, session)
    try:
        materialized = await get_artifact_storage(STORAGE_ROOT).materialize(artifact.storage_key)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Artifact storage is temporarily unavailable") from exc
    if materialized is None:
        raise HTTPException(status_code=410, detail="Artifact content is no longer available")
    extension = Path(artifact.filename).suffix.lower()
    try:
        content = await _extract(materialized.path, extension)
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail="File content could not be parsed") from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Extraction failed: {type(exc).__name__}") from exc
    finally:
        if materialized.cleanup_after_use:
            await asyncio.to_thread(materialized.path.unlink, missing_ok=True)
    truncated = len(content) > MAX_EXTRACT_CHARS
    return ExtractionResponse(
        artifact_id=artifact.id, filename=artifact.filename, format=extension.lstrip("."),
        text=content[:MAX_EXTRACT_CHARS], truncated=truncated,
    )


@router.delete("/{artifact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_artifact(
    artifact_id: str,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    artifact = await _owned_artifact(artifact_id, owner_id, session)
    try:
        await get_artifact_storage(STORAGE_ROOT).delete(artifact.storage_key)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Artifact storage cleanup is temporarily unavailable") from exc
    await session.delete(artifact)
    await session.commit()
