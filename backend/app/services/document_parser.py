from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.services.chunking import TextSegment


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
CONTENT_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    ".txt": {"text/plain"},
    ".md": {"text/markdown", "text/plain"},
}


def extract_segments(path: Path, extension: str) -> list[TextSegment]:
    """Extract text with the strongest source location available from each format."""
    if extension == ".pdf":
        reader = PdfReader(str(path))
        segments: list[TextSegment] = []
        offset = 0
        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text:
                segments.append(TextSegment(page_text, page_number=page_number, source_start=offset))
                offset += len(page_text) + 1
        return segments

    if extension == ".docx":
        document = DocxDocument(str(path))
        segments = []
        offset = 0
        section: str | None = None
        for paragraph in document.paragraphs:
            value = paragraph.text
            if not value.strip():
                continue
            style_name = (paragraph.style.name or "") if paragraph.style else ""
            if style_name.lower().startswith("heading"):
                section = value.strip()[:512]
            segments.append(TextSegment(value, section=section, source_start=offset))
            offset += len(value) + 1
        return segments

    text = path.read_text(encoding="utf-8-sig")
    return [TextSegment(text)] if text else []


def extract_text(path: Path, extension: str) -> str:
    return "\\n".join(segment.text for segment in extract_segments(path, extension)).strip()
