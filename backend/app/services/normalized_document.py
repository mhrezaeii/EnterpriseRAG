from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from app.services.chunking import TextSegment

BlockType = Literal["paragraph", "heading", "table", "text", "markdown", "json"]


@dataclass(frozen=True, slots=True)
class NormalizedBlock:
    """A format-neutral content block with source provenance."""

    block_type: BlockType
    text: str
    source_start: int = 0
    page_number: int | None = None
    section: str | None = None
    worksheet: str | None = None
    row_start: int | None = None
    row_end: int | None = None
    table_headers: tuple[str, ...] = ()
    table_rows: tuple[tuple[str, ...], ...] = ()\n    json_path: str | None = None


@dataclass(frozen=True, slots=True)
class NormalizedDocument:
    """Canonical parser output; source-specific coordinates remain explicit."""

    source_format: str
    title: str | None
    blocks: tuple[NormalizedBlock, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_text_segments(self) -> list[TextSegment]:
        return [
            TextSegment(
                text=block.text,
                page_number=block.page_number,
                section=block.section,
                source_start=block.source_start,
            )
            for block in self.blocks
            if block.text
        ]
