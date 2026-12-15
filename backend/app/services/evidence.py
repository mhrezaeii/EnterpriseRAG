from dataclasses import dataclass
import json

from app.schemas.search import SearchHit


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    source_id: str
    chunk_id: str
    document_id: str
    document_title: str | None
    source_filename: str | None
    page_start: int | None
    page_end: int | None
    section: str | None
    content: str


def assemble_evidence(
    hits: list[SearchHit],
    *,
    max_items: int = 8,
    max_total_chars: int = 12000,
    max_chars_per_item: int = 2500,
) -> list[EvidenceItem]:
    if min(max_items, max_total_chars, max_chars_per_item) < 1:
        raise ValueError("Evidence limits must be positive")
    evidence: list[EvidenceItem] = []
    seen: set[str] = set()
    remaining = max_total_chars
    for hit in hits:
        chunk_id = str(hit.chunk_id)
        if chunk_id in seen:
            continue
        if len(evidence) >= max_items or remaining <= 0:
            break
        content = hit.content[: min(max_chars_per_item, remaining)].strip()
        if not content:
            continue
        source_id = f"S{len(evidence) + 1}"
        evidence.append(
            EvidenceItem(
                source_id=source_id,
                chunk_id=chunk_id,
                document_id=str(hit.document_id),
                document_title=hit.document_title,
                source_filename=hit.source_filename,
                page_start=hit.page_start,
                page_end=hit.page_end,
                section=hit.section,
                content=content,
            )
        )
        seen.add(chunk_id)
        remaining -= len(content)
    return evidence


def serialize_evidence(evidence: list[EvidenceItem]) -> str:
    return json.dumps(
        [
            {
                "source_id": item.source_id,
                "document_title": item.document_title,
                "source_filename": item.source_filename,
                "page_start": item.page_start,
                "page_end": item.page_end,
                "section": item.section,
                "content": item.content,
            }
            for item in evidence
        ],
        ensure_ascii=False,
    )
