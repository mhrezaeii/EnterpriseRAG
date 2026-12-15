import uuid

from pydantic import BaseModel, Field, model_validator


class SearchFilters(BaseModel):
    document_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)
    source_filenames: list[str] | None = Field(default=None, max_length=50)
    sections: list[str] | None = Field(default=None, max_length=50)
    page_from: int | None = Field(default=None, ge=1)
    page_to: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_page_range(self):
        if self.page_from is not None and self.page_to is not None and self.page_from > self.page_to:
            raise ValueError("page_from must be less than or equal to page_to")
        for field_name in ("source_filenames", "sections"):
            values = getattr(self, field_name)
            if values is not None and any(not value.strip() for value in values):
                raise ValueError(f"{field_name} entries must not be blank")
        return self


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    collection_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    limit: int = Field(default=10, ge=1, le=50)
    filters: SearchFilters | None = None


class SearchHit(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str | None = None
    source_filename: str | None = None
    content: str
    score: float
    page_start: int | None
    page_end: int | None
    section: str | None


class SearchDiagnostics(BaseModel):
    total_ms: float
    lexical_ms: float
    embedding_ms: float
    vector_ms: float
    fusion_ms: float
    rerank_ms: float = 0.0
    reranked: bool = False
    lexical_candidates: int
    vector_candidates: int
    returned: int
    filters_applied: bool
    collection_scope_size: int


class SearchResponse(BaseModel):
    query: str
    mode: str
    diagnostics: SearchDiagnostics
    results: list[SearchHit]
