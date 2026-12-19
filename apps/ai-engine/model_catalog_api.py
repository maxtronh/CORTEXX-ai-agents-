"""Authenticated read-only catalogue for approved local Ollama models."""
from fastapi import APIRouter, Depends

from cortexx_core.api_auth import authenticated_user
from model_catalog import get_model_catalog

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("/catalog")
async def list_model_catalog(_: str = Depends(authenticated_user)) -> dict:
    return {
        "inference_policy": "local_only",
        "provider": "ollama",
        "models": get_model_catalog(),
    }
