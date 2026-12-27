import json
import re
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from pypdf import PdfReader

from app.services.chunking import TextSegment
from app.services.normalized_document import NormalizedBlock, NormalizedDocument


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown", ".xlsx", ".json", ".jsonl"}
CONTENT_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    ".txt": {"text/plain"},
    ".md": {"text/markdown", "text/plain"},
    ".markdown": {"text/markdown", "text/plain"},
    ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
    ".json": {"application/json"},
    ".jsonl": {"application/json", "application/jsonl", "application/x-ndjson", "application/ndjson", "text/plain"},
}
MAX_JSON_DEPTH = 64


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    isoformat = getattr(value, "isoformat", None)
    if callable(isoformat):
        return isoformat()
    return str(value).strip()


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_nonstandard_json_constant(value: str) -> None:
    raise ValueError(f"Non-standard JSON constant is not allowed: {value}")


def _json_path_for_key(parent: str, key: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
        return f"{parent}.{key}"
    return f"{parent}[{json.dumps(key, ensure_ascii=False)}]"


def _parse_json(path: Path, title: str | None) -> NormalizedDocument:
    max_depth = MAX_JSON_DEPTH
    try:
        value = json.loads(
            path.read_text(encoding="utf-8-sig"),
            object_pairs_hook=_reject_duplicate_json_keys,
            parse_constant=_reject_nonstandard_json_constant,
        )
    except UnicodeDecodeError as exc:
        raise ValueError("JSON document must be UTF-8 encoded") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON document at line {exc.lineno}, column {exc.colno}") from exc
    except RecursionError as exc:
        raise ValueError(f"JSON nesting exceeds the maximum depth of {max_depth}") from exc

    # Preserve object records in top-level arrays (for example conversation exports).
    if isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
        record_blocks: list[NormalizedBlock] = []
        offset = 0
        for index, record in enumerate(value):
            rendered = json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False)
            text = f"Record {index + 1}:\n{rendered}"
            record_blocks.append(
                NormalizedBlock(
                    block_type="json",
                    text=text,
                    source_start=offset,
                    section=f"JSON record {index + 1}",
                    json_path=f"$[{index}]",
                )
            )
            offset += len(text) + 1
        return NormalizedDocument(
            ".json", title, tuple(record_blocks),
            {
                "root_type": "list",
                "record_count": len(record_blocks),
                "leaf_count": len(record_blocks),
                "max_depth": 1,
            },
        )

    stack: list[tuple[Any, str, int]] = [(value, "$", 0)]
    blocks: list[NormalizedBlock] = []
    offset = 0
    observed_depth = 0
    while stack:
        current, json_path, depth = stack.pop()
        observed_depth = max(observed_depth, depth)
        if depth > max_depth:
            raise ValueError(f"JSON nesting exceeds the maximum depth of {max_depth}")
        if current is None:
            continue
        if isinstance(current, dict) and current:
            for key, child in reversed(list(current.items())):
                stack.append((child, _json_path_for_key(json_path, key), depth + 1))
            continue
        if isinstance(current, list) and current:
            for index in range(len(current) - 1, -1, -1):
                stack.append((current[index], f"{json_path}[{index}]", depth + 1))
            continue

        rendered_value = (
            current
            if isinstance(current, str)
            else json.dumps(current, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        )
        text = f"JSON path: {json_path}\nValue: {rendered_value}"
        blocks.append(
            NormalizedBlock(
                block_type="json",
                text=text,
                source_start=offset,
                section=f"JSON: {json_path}",
                json_path=json_path,
            )
        )
        offset += len(text) + 1

    return NormalizedDocument(
        ".json",
        title,
        tuple(blocks),
        {
            "root_type": type(value).__name__,
            "leaf_count": len(blocks),
            "max_depth": observed_depth,
        },
    )


def _parse_jsonl(path: Path, title: str | None) -> NormalizedDocument:
    blocks: list[NormalizedBlock] = []
    offset = 0
    record_count = 0
    try:
        with path.open("r", encoding="utf-8-sig") as source:
            for line_number, raw_line in enumerate(source, start=1):
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    value = json.loads(
                        line,
                        object_pairs_hook=_reject_duplicate_json_keys,
                        parse_constant=_reject_nonstandard_json_constant,
                    )
                except (json.JSONDecodeError, ValueError) as exc:
                    raise ValueError(f"Invalid JSONL record at line {line_number}: {exc}") from exc
                if value is None:
                    continue
                rendered = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
                text = f"Record {record_count + 1} (line {line_number}):\n{rendered}"
                blocks.append(
                    NormalizedBlock(
                        block_type="json",
                        text=text,
                        source_start=offset,
                        section=f"JSONL record {record_count + 1}",
                        json_path=f"$[{record_count}]",
                    )
                )
                offset += len(text) + 1
                record_count += 1
    except UnicodeDecodeError as exc:
        raise ValueError("JSONL document must be UTF-8 encoded") from exc
    return NormalizedDocument(
        ".jsonl", title, tuple(blocks),
        {"root_type": "jsonl", "record_count": record_count, "leaf_count": record_count},
    )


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
    if extension.lower() == ".json":
        return _parse_json(path, title)
    if extension.lower() == ".jsonl":
        return _parse_jsonl(path, title)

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
    blocks = (NormalizedBlock("markdown" if extension in {".md", ".markdown"} else "text", text),) if text else ()
    return NormalizedDocument(extension, title, blocks)


def extract_segments(path: Path, extension: str) -> list[TextSegment]:
    """Compatibility adapter for the existing chunking pipeline."""
    return parse_document(path, extension, title=path.stem).to_text_segments()


def extract_text(path: Path, extension: str) -> str:
    return "\n".join(segment.text for segment in extract_segments(path, extension)).strip()
