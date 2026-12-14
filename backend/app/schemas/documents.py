import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    collection_id: uuid.UUID
    title: str
    status: str
    created_at: datetime


class IngestionJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    status: str
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None


class DocumentUploadResponse(BaseModel):
    document: DocumentRead
    job: IngestionJobRead
