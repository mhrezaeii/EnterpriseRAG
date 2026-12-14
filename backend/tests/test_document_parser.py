from pathlib import Path

from docx import Document
import pytest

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
