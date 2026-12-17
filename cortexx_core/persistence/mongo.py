from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from pymongo import AsyncMongoClient
from pymongo.collection import Collection


class ExtractedDocumentRepository:
    """MongoDB storage for flexible extracted structures, not source file bytes."""

    def __init__(self, collection: Collection):
        self.collection = collection

    @classmethod
    def from_env(cls) -> "ExtractedDocumentRepository":
        client = AsyncMongoClient(os.getenv("MONGODB_URI", "mongodb://localhost:27017"), serverSelectionTimeoutMS=3000)
        database = os.getenv("MONGODB_DATABASE", "cortexx")
        return cls(client[database]["extracted_documents"])

    async def put(self, *, owner_id: str, project_id: str, workspace_id: str,
                  document_type: str, payload: dict[str, Any]) -> str:
        record = {
            "owner_id": owner_id, "project_id": project_id, "workspace_id": workspace_id,
            "document_type": document_type, "payload": payload,
            "updated_at": datetime.now(timezone.utc),
        }
        result = await self.collection.insert_one(record)
        return str(result.inserted_id)

    async def get(self, *, document_id: str, owner_id: str) -> dict[str, Any] | None:
        from bson import ObjectId
        if not ObjectId.is_valid(document_id):
            return None
        return await self.collection.find_one({"_id": ObjectId(document_id), "owner_id": owner_id}, {"_id": 0})
