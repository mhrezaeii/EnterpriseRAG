from pathlib import Path

from docx import Document
from openpyxl import Workbook


from app.services.document_parser import extract_segments, extract_text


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
