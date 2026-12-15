import uuid

from pydantic import BaseModel

from app.schemas.search import SearchDiagnostics, SearchRequest


class AnswerRequest(SearchRequest):
    conversation_id: uuid.UUID | None = None


class AnswerCitation(BaseModel):
    source_id: str
    chunk_id: str
    document_id: str
    document_title: str | None
    source_filename: str | None
    page_start: int | None
    page_end: int | None
    section: str | None


class AnswerResponse(BaseModel):
    query: str
    answer: str
    abstained: bool
    reason: str | None
    citations: list[AnswerCitation]
    retrieval_diagnostics: SearchDiagnostics
    conversation_id: uuid.UUID
