from pathlib import Path

from docx import Document
from openpyxl import Workbook


from app.services.document_parser import extract_segments, extract_text, parse_document


def test_text_parser_reads_utf8_text(tmp_path: Path) -> None:
    source = tmp_path / "policy.txt"
    source.write_text("Retention period is seven years.", encoding="utf-8")
    assert extract_text(source, ".txt") == "Retention period is seven years."


def test_markdown_parser_preserves_markdown_content(tmp_path: Path) -> None:
    source = tmp_path / "guide.md"
    source.write_text("# Security\n\nUse MFA.", encoding="utf-8")
    assert extract_text(source, ".md") == "# Security\n\nUse MFA."


def test_text_parser_removes_utf8_bom(tmp_path: Path) -> None:
    source = tmp_path / "bom.txt"
    source.write_bytes(b"\xef\xbb\xbfHello")
    assert extract_text(source, ".txt") == "Hello"


def test_empty_text_file_returns_no_segments(tmp_path: Path) -> None:
    source = tmp_path / "empty.txt"
    source.write_text("", encoding="utf-8")
    assert extract_segments(source, ".txt") == []


def test_docx_parser_preserves_heading_context_and_offsets(tmp_path: Path) -> None:
    source = tmp_path / "policy.docx"
    document = Document()
    document.add_heading("Retention", level=1)
    document.add_paragraph("Keep records for seven years.")
    document.add_paragraph("   ")
    document.add_heading("Deletion", level=2)
    document.add_paragraph("Delete securely.")
    document.save(source)

    segments = extract_segments(source, ".docx")

    assert [segment.text for segment in segments] == [
        "Retention",
        "Keep records for seven years.",
        "Deletion",
        "Delete securely.",
    ]
    assert [segment.section for segment in segments] == [
        "Retention",
        "Retention",
        "Deletion",
        "Deletion",
    ]
    assert segments[0].source_start == 0
    assert segments[1].source_start == len("Retention") + 1


def test_pdf_parser_preserves_page_numbers_and_offsets(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "report.pdf"
    source.write_bytes(b"placeholder")

    class Page:
        def __init__(self, value: str):
            self.value = value

        def extract_text(self):
            return self.value

    class Reader:
        def __init__(self, path: str):
            self.pages = [Page("First page"), Page(""), Page("Third page")]

    monkeypatch.setattr("app.services.document_parser.PdfReader", Reader)
    segments = extract_segments(source, ".pdf")

    assert [segment.text for segment in segments] == ["First page", "Third page"]
    assert [segment.page_number for segment in segments] == [1, 3]
    assert segments[1].source_start == len("First page") + 1


def test_extract_text_joins_pdf_pages_with_newlines(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "report.pdf"
    source.write_bytes(b"placeholder")

    class Page:
        def __init__(self, value: str):
            self.value = value

        def extract_text(self):
            return self.value

    class Reader:
        def __init__(self, path: str):
            self.pages = [Page("First"), Page("Second")]

    monkeypatch.setattr("app.services.document_parser.PdfReader", Reader)
    assert extract_text(source, ".pdf") == "First\nSecond"


def test_xlsx_parser_preserves_sheet_headers_rows_and_offsets(tmp_path: Path) -> None:
    source = tmp_path / "employees.xlsx"
    workbook = Workbook()
    employees = workbook.active
    employees.title = "Employees"
    employees.append(["Employee ID", "Name", "Department"])
    employees.append([1001, "Ada", "Research"])
    employees.append([1002, "Lin", "Engineering"])
    policies = workbook.create_sheet("Policies")
    policies.append(["Policy", "Retention"])
    policies.append(["Records", "7 years"])
    workbook.save(source)
    workbook.close()

    segments = extract_segments(source, ".xlsx")

    assert [segment.section for segment in segments] == ["Sheet: Employees", "Sheet: Policies"]
    assert "Headers: Employee ID | Name | Department" in segments[0].text
    assert "Row 2: Employee ID: 1001 | Name: Ada | Department: Research" in segments[0].text
    assert "Row 3: Employee ID: 1002 | Name: Lin | Department: Engineering" in segments[0].text
    assert segments[1].source_start == len(segments[0].text) + 1
    assert "Row 2: Policy: Records | Retention: 7 years" in segments[1].text


def test_xlsx_parser_preserves_duplicate_and_blank_headers(tmp_path: Path) -> None:
    source = tmp_path / "headers.xlsx"
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(["Name", "Name", None])
    worksheet.append(["Ada", "Lovelace", "Analytical Engine"])
    workbook.save(source)
    workbook.close()

    text = extract_text(source, ".xlsx")

    assert "Headers: Name | Name (2) | Column C" in text
    assert "Name (2): Lovelace" in text
    assert "Column C: Analytical Engine" in text


def test_empty_xlsx_workbook_returns_no_segments(tmp_path: Path) -> None:
    source = tmp_path / "empty.xlsx"
    workbook = Workbook()
    workbook.active.title = "Empty"
    workbook.save(source)
    workbook.close()

    assert extract_segments(source, ".xlsx") == []


def test_normalized_xlsx_representation_retains_structured_table_provenance(tmp_path: Path) -> None:
    source = tmp_path / "ledger.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Ledger"
    sheet.append(["Account", "Balance"])
    sheet.append(["A-100", 125.5])
    workbook.save(source)
    workbook.close()

    normalized = parse_document(source, ".xlsx", title="ledger")

    assert normalized.source_format == ".xlsx"
    assert normalized.title == "ledger"
    assert len(normalized.blocks) == 1
    block = normalized.blocks[0]
    assert block.block_type == "table"
    assert block.worksheet == "Ledger"
    assert block.section == "Sheet: Ledger"
    assert block.row_start == 1
    assert block.row_end == 2
    assert block.table_headers == ("Account", "Balance")
    assert block.table_rows == (("A-100", "125.5"),)
    assert "Row 2: Account: A-100 | Balance: 125.5" in block.text
    assert normalized.to_dict()["blocks"][0]["worksheet"] == "Ledger"


def test_normalized_docx_representation_classifies_headings_and_paragraphs(tmp_path: Path) -> None:
    source = tmp_path / "policy.docx"
    document = Document()
    document.add_heading("Retention", level=1)
    document.add_paragraph("Keep records.")
    document.save(source)

    normalized = parse_document(source, ".docx")

    assert [block.block_type for block in normalized.blocks] == ["heading", "paragraph"]
    assert [block.section for block in normalized.blocks] == ["Retention", "Retention"]
    assert normalized.blocks[1].source_start == len("Retention") + 1


def test_normalized_text_representation_preserves_original_content(tmp_path: Path) -> None:
    source = tmp_path / "guide.md"
    content = "# Security\n\nUse MFA."
    source.write_text(content, encoding="utf-8")

    normalized = parse_document(source, ".md")

    assert normalized.blocks[0].block_type == "markdown"
    assert normalized.blocks[0].text == content
    assert normalized.to_text_segments()[0].text == content


def test_json_parser_preserves_nested_paths_arrays_and_unicode(tmp_path: Path) -> None:
    source = tmp_path / "company.json"
    source.write_text(
        '{"company":{"name":"دژو","employees":[{"name":"Ada"},{"name":"Lin"}]},"active":true}',
        encoding="utf-8",
    )

    normalized = parse_document(source, ".json", title="company")

    assert normalized.source_format == ".json"
    assert normalized.title == "company"
    assert normalized.metadata == {"root_type": "dict", "leaf_count": 4, "max_depth": 4}
    assert [block.json_path for block in normalized.blocks] == [
        "$.company.name",
        "$.company.employees[0].name",
        "$.company.employees[1].name",
        "$.active",
    ]
    assert "JSON path: $.company.name\nValue: دژو" in normalized.blocks[0].text
    assert normalized.blocks[1].section == "JSON: $.company.employees[0].name"
    assert normalized.to_text_segments()[0].section == "JSON: $.company.name"


def test_json_parser_supports_non_identifier_keys_and_empty_containers(tmp_path: Path) -> None:
    source = tmp_path / "edge-cases.json"
    source.write_text('{"display name":"Ada","empty_object":{},"empty_array":[]}', encoding="utf-8")

    segments = extract_segments(source, ".json")

    assert len(segments) == 3
    assert '$["display name"]' in segments[0].text
    assert "Value: {}" in segments[1].text
    assert "Value: []" in segments[2].text


def test_json_parser_rejects_invalid_json(tmp_path: Path) -> None:
    import pytest

    source = tmp_path / "invalid.json"
    source.write_text('{"name": }', encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid JSON document"):
        parse_document(source, ".json")


def test_json_parser_rejects_duplicate_keys_and_nonstandard_constants(tmp_path: Path) -> None:
    import pytest

    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('{"role":"user","role":"admin"}', encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate JSON object key"):
        parse_document(duplicate, ".json")

    nonstandard = tmp_path / "nan.json"
    nonstandard.write_text('{"score":NaN}', encoding="utf-8")
    with pytest.raises(ValueError, match="Non-standard JSON constant"):
        parse_document(nonstandard, ".json")


def test_json_parser_enforces_maximum_nesting_depth(tmp_path: Path) -> None:
    import pytest
    from app.services.document_parser import MAX_JSON_DEPTH

    source = tmp_path / "deep.json"
    source.write_text('{"a":' * (MAX_JSON_DEPTH + 1) + '"value"' + "}" * (MAX_JSON_DEPTH + 1), encoding="utf-8")

    with pytest.raises(ValueError, match="maximum depth"):
        parse_document(source, ".json")


def test_json_extension_and_content_type_are_registered() -> None:
    from app.services.document_parser import CONTENT_TYPES, SUPPORTED_EXTENSIONS

    assert ".json" in SUPPORTED_EXTENSIONS
    assert "application/json" in CONTENT_TYPES[".json"]


def test_jsonl_parser_preserves_records_unicode_and_line_numbers(tmp_path: Path) -> None:
    source = tmp_path / "chat.jsonl"
    source.write_text(
        '{"role":"user","content":"سلام"}\n\n{"role":"assistant","content":"درود"}\n',
        encoding="utf-8",
    )
    normalized = parse_document(source, ".jsonl", title="chat")
    assert normalized.source_format == ".jsonl"
    assert normalized.metadata["record_count"] == 2
    assert len(normalized.blocks) == 2
    assert '"content": "سلام"' in normalized.blocks[0].text
    assert normalized.blocks[1].section == "JSONL record 2"


def test_jsonl_parser_reports_invalid_record_line(tmp_path: Path) -> None:
    import pytest
    source = tmp_path / "broken.jsonl"
    source.write_text('{"ok":true}\n{invalid}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="line 2"):
        parse_document(source, ".jsonl")


def test_json_parser_omits_null_values_from_searchable_blocks(tmp_path: Path) -> None:
    source = tmp_path / "nullable.json"
    source.write_text(
        '{"visible":"keep me","empty":null,"items":[null,"also keep"]}',
        encoding="utf-8",
    )
    normalized = parse_document(source, ".json")
    assert len(normalized.blocks) == 2
    assert all("null" not in block.text for block in normalized.blocks)


def test_jsonl_extension_and_content_types_are_registered() -> None:
    from app.services.document_parser import CONTENT_TYPES, SUPPORTED_EXTENSIONS

    assert ".jsonl" in SUPPORTED_EXTENSIONS
    assert "application/x-ndjson" in CONTENT_TYPES[".jsonl"]


def test_json_top_level_record_array_keeps_each_object_intact(tmp_path: Path) -> None:
    source = tmp_path / "conversations.json"
    source.write_text(
        '[{"messages":[{"role":"user","content":"سلام"},{"role":"assistant","content":"درود"}]}]',
        encoding="utf-8",
    )
    normalized = parse_document(source, ".json")
    assert normalized.metadata["record_count"] == 1
    assert len(normalized.blocks) == 1
    assert '"role": "user"' in normalized.blocks[0].text
    assert '"role": "assistant"' in normalized.blocks[0].text
