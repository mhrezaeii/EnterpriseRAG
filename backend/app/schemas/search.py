import uuid
from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    collection_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    limit: int = Field(default=10, ge=1, le=50)


class SearchHit(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    content: str
    score: float
    page_start: int | None
    page_end: int | None
    section: str | None


class SearchResponse(BaseModel):
    query: str
    mode: str
    results: list[SearchHit]
