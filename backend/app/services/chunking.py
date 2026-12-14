from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TextSegment:
    text: str
    page_number: int | None = None
    section: str | None = None
    source_start: int = 0


@dataclass(frozen=True, slots=True)
class TextChunk:
    text: str
    chunk_index: int
    page_start: int | None
    page_end: int | None
    section: str | None
    start_char: int
    end_char: int


def chunk_segments(segments: list[TextSegment], *, chunk_size: int = 1000, overlap: int = 150) -> list[TextChunk]:
    """Split source segments while retaining page, section, and source character offsets."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be non-negative and smaller than chunk_size")

    chunks: list[TextChunk] = []
    for segment in segments:
        text = segment.text
        if not text:
            continue
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            if end < len(text):
                boundary = max(
                    text.rfind(". ", start, end),
                    text.rfind("! ", start, end),
                    text.rfind("? ", start, end),
                    text.rfind(" ", start, end),
                )
                if boundary > start + chunk_size // 2:
                    end = boundary + (1 if text[boundary] == " " else 0)
            piece = text[start:end].strip()
            if piece:
                left_trim = len(text[start:end]) - len(text[start:end].lstrip())
                right_trim = len(text[start:end].rstrip())
                chunks.append(
                    TextChunk(
                        text=piece,
                        chunk_index=len(chunks),
                        page_start=segment.page_number,
                        page_end=segment.page_number,
                        section=segment.section,
                        start_char=segment.source_start + start + left_trim,
                        end_char=segment.source_start + start + right_trim,
                    )
                )
            if end >= len(text):
                break
            start = max(start + 1, end - overlap)
    return chunks
