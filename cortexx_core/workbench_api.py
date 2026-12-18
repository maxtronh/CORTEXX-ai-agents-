from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from cortexx_core.api_auth import authenticated_user
from cortexx_core.job_api import get_session
from cortexx_core.persistence.postgres import (
    ProjectRepository,
    WorkbenchMessage,
    WorkbenchSession,
    utcnow,
)

router = APIRouter(prefix="/api/workbench", tags=["workbench"])


class SessionCreate(BaseModel):
    title: str = Field(default="New chat", min_length=1, max_length=200)
    project_id: str | None = None


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    owner_id: str
    project_id: str | None
    title: str
    status: str
    created_at: datetime
    updated_at: datetime


class MessageCreate(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    session_id: str
    owner_id: str
    role: str
    content: str
    metadata_json: dict[str, Any]
    created_at: datetime


class SessionDetail(SessionResponse):
    messages: list[MessageResponse]


@router.get("/sessions", response_model=list[SessionResponse])
async def list_sessions(
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    result = await session.execute(
        select(WorkbenchSession)
        .where(WorkbenchSession.owner_id == owner_id, WorkbenchSession.status == "active")
        .order_by(WorkbenchSession.updated_at.desc())
        .limit(50)
    )
    return result.scalars().all()


@router.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    body: SessionCreate,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    if body.project_id is not None:
        project = await ProjectRepository(session).get_owned(
            project_id=body.project_id, owner_id=owner_id,
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
    item = WorkbenchSession(
        id=str(uuid4()), owner_id=owner_id, project_id=body.project_id,
        title=body.title.strip() or "New chat", status="active",
    )
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return item


@router.get("/sessions/{session_id}", response_model=SessionDetail)
async def get_session_detail(
    session_id: str,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    result = await session.execute(
        select(WorkbenchSession).where(
            WorkbenchSession.id == session_id,
            WorkbenchSession.owner_id == owner_id,
        )
    )
    item = result.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Session not found")
    messages = await session.execute(
        select(WorkbenchMessage)
        .where(
            WorkbenchMessage.session_id == session_id,
            WorkbenchMessage.owner_id == owner_id,
        )
        .order_by(WorkbenchMessage.created_at.asc(), WorkbenchMessage.id.asc())
        .limit(500)
    )
    return SessionDetail(
        id=item.id, owner_id=item.owner_id, project_id=item.project_id,
        title=item.title, status=item.status, created_at=item.created_at,
        updated_at=item.updated_at, messages=messages.scalars().all(),
    )


@router.post(
    "/sessions/{session_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def append_message(
    session_id: str,
    body: MessageCreate,
    owner_id: str = Depends(authenticated_user),
    session=Depends(get_session),
):
    result = await session.execute(
        select(WorkbenchSession).where(
            WorkbenchSession.id == session_id,
            WorkbenchSession.owner_id == owner_id,
            WorkbenchSession.status == "active",
        )
    )
    item = result.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Session not found")
    content = body.content.strip()
    if not content:
        raise HTTPException(status_code=422, detail="Message content must not be blank")
    message = WorkbenchMessage(
        id=str(uuid4()), session_id=session_id, owner_id=owner_id,
        role=body.role, content=content, metadata_json=body.metadata_json,
    )
    session.add(message)
    item.updated_at = utcnow()
    if body.role == "user" and item.title == "New chat":
        item.title = content.splitlines()[0][:200] or "New chat"
    await session.commit()
    await session.refresh(message)
    return message
