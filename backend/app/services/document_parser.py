from pathlib import Path

from docx import Document as DocxDocument
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from pypdf import PdfReader

from app.services.chunking import TextSegment
from app.services.normalized_document import NormalizedBlock, NormalizedDocument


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


def _parse_xlsx(path: Path, title: str | None) -> NormalizedDocument:
    workbook = load_workbook(path, read_only=True, data_only=False)
    blocks: list[NormalizedBlock] = []
    offset = 0
    try:
        for worksheet in workbook.worksheets:
            rows = enumerate(worksheet.iter_rows(values_only=True), start=1)
            header_row: tuple[object, ...] | None = None
            header_number: int | None = None
            for row_number, row in rows:
                if any(_cell_text(value) for value in row):
                    header_row, header_number = row, row_number
                    break
            if header_row is None or header_number is None:
                continue

            headers: list[str] = []
            occurrences: dict[str, int] = {}
            for column_number, value in enumerate(header_row, start=1):
                label = _cell_text(value) or f"Column {get_column_letter(column_number)}"
                occurrences[label] = occurrences.get(label, 0) + 1
                if occurrences[label] > 1:
                    label = f"{label} ({occurrences[label]})"
                headers.append(label)

            table_rows: list[tuple[str, ...]] = []
            rendered_rows: list[str] = []
            last_row = header_number
            for row_number, row in rows:
                values = tuple(_cell_text(value) for value in row)
                if not any(values):
                    continue
                last_row = row_number
                table_rows.append(values)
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
                    rendered_rows.append(f"Row {row_number}: " + " | ".join(fields))

            lines = ["Headers: " + " | ".join(headers), *rendered_rows]
            text = "\n".join(lines)
            blocks.append(
                NormalizedBlock(
                    block_type="table",
                    text=text,
                    source_start=offset,
                    section=f"Sheet: {worksheet.title}",
                    worksheet=worksheet.title,
                    row_start=header_number,
                    row_end=last_row,
                    table_headers=tuple(headers),
                    table_rows=tuple(table_rows),
                )
            )
            offset += len(text) + 1
    finally:
        workbook.close()
    return NormalizedDocument(".xlsx", title, tuple(blocks), {"worksheet_count": len(workbook.sheetnames)})


def parse_document(path: Path, extension: str, *, title: str | None = None) -> NormalizedDocument:
    """Parse supported formats into a canonical block model with source coordinates."""
    if extension == ".pdf":
        reader = PdfReader(str(path))
        blocks: list[NormalizedBlock] = []
        offset = 0
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if text:
                blocks.append(NormalizedBlock("paragraph", text, offset, page_number=page_number))
                offset += len(text) + 1
        return NormalizedDocument(extension, title, tuple(blocks), {"page_count": len(reader.pages)})

    if extension == ".docx":
        document = DocxDocument(str(path))
        blocks = []
        offset = 0
        section: str | None = None
        for paragraph in document.paragraphs:
            value = paragraph.text
            if not value.strip():
                continue
            style_name = (paragraph.style.name or "") if paragraph.style else ""
            is_heading = style_name.lower().startswith("heading")
            if is_heading:
                section = value.strip()[:512]
            blocks.append(
                NormalizedBlock(
                    "heading" if is_heading else "paragraph",
                    value,
                    offset,
                    section=section,
                )
            )
            offset += len(value) + 1
        return NormalizedDocument(extension, title, tuple(blocks))

    if extension == ".xlsx":
        return _parse_xlsx(path, title)

    text = path.read_text(encoding="utf-8-sig")
    blocks = (NormalizedBlock("markdown" if extension == ".md" else "text", text),) if text else ()
    return NormalizedDocument(extension, title, blocks)


def extract_segments(path: Path, extension: str) -> list[TextSegment]:
    """Compatibility adapter for the existing chunking pipeline."""
    return parse_document(path, extension, title=path.stem).to_text_segments()


def extract_text(path: Path, extension: str) -> str:
    return "\n".join(segment.text for segment in extract_segments(path, extension)).strip()
