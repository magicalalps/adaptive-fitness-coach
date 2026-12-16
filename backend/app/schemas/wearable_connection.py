import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.ingestion import SourcePlatform


class WearableConnectionCreate(BaseModel):
    platform: SourcePlatform
    granted_scopes: list[str] = []


class WearableConnectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    platform: str
    status: str
    granted_scopes: list[str]
    last_successful_sync_at: datetime | None
    created_at: datetime
