from pathlib import Path

from docx import Document as DocxDocument
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from pypdf import PdfReader

from app.services.chunking import TextSegment


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".xlsx"}
CONTENT_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    ".txt": {"text/plain"},
    ".md": {"text/markdown", "text/plain"},
    ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
}


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    isoformat = getattr(value, "isoformat", None)
    if callable(isoformat):
        return isoformat()
    return str(value).strip()


def _extract_xlsx_segments(path: Path) -> list[TextSegment]:
    """Normalize workbook sheets into row-aware text while retaining sheet provenance."""
    workbook = load_workbook(path, read_only=True, data_only=False)
    segments: list[TextSegment] = []
    offset = 0

    try:
        for worksheet in workbook.worksheets:
            rows = enumerate(worksheet.iter_rows(values_only=True), start=1)
            header_row: tuple[object, ...] | None = None

            for _, row in rows:
                if any(_cell_text(value) for value in row):
                    header_row = row
                    break

            if header_row is None:
                continue

            headers: list[str] = []
            occurrences: dict[str, int] = {}
            for column_number, value in enumerate(header_row, start=1):
                label = _cell_text(value) or f"Column {get_column_letter(column_number)}"
                occurrences[label] = occurrences.get(label, 0) + 1
                if occurrences[label] > 1:
                    label = f"{label} ({occurrences[label]})"
                headers.append(label)

            lines = ["Headers: " + " | ".join(headers)]
            for row_number, row in rows:
                values = [_cell_text(value) for value in row]
                if not any(values):
                    continue

                fields = []
                for column_number, value in enumerate(values, start=1):
                    if not value:
                        continue
                    header = (
                        headers[column_number - 1]
                        if column_number <= len(headers)
                        else f"Column {get_column_letter(column_number)}"
                    )
                    fields.append(f"{header}: {value}")

                if fields:
                    lines.append(f"Row {row_number}: " + " | ".join(fields))

            normalized_text = "\n".join(lines)
            if normalized_text:
                segments.append(
                    TextSegment(
                        normalized_text,
                        section=f"Sheet: {worksheet.title}",
                        source_start=offset,
                    )
                )
                offset += len(normalized_text) + 1
    finally:
        workbook.close()

    return segments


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

    if extension == ".xlsx":
        return _extract_xlsx_segments(path)

    text = path.read_text(encoding="utf-8-sig")
    return [TextSegment(text)] if text else []


def extract_text(path: Path, extension: str) -> str:
    return "\n".join(segment.text for segment in extract_segments(path, extension)).strip()
