from pathlib import Path

from app.services.document_parser import extract_text


def test_text_parser_reads_utf8_text(tmp_path: Path) -> None:
    source = tmp_path / "policy.txt"
    source.write_text("Retention period is seven years.", encoding="utf-8")
    assert extract_text(source, ".txt") == "Retention period is seven years."


def test_markdown_parser_preserves_markdown_content(tmp_path: Path) -> None:
    source = tmp_path / "guide.md"
    source.write_text("# Security\n\nUse MFA.", encoding="utf-8")
    assert extract_text(source, ".md") == "# Security\n\nUse MFA."
