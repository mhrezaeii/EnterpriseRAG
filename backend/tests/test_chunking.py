import pytest

from app.services.chunking import TextSegment, chunk_segments


def test_chunking_preserves_page_and_source_offsets() -> None:
    source = "Alpha sentence. Beta sentence. Gamma sentence."
    chunks = chunk_segments(
        [TextSegment(source, page_number=3, section="Overview", source_start=120)], chunk_size=22, overlap=5
    )
    assert len(chunks) >= 2
    assert all(chunk.page_start == 3 and chunk.page_end == 3 for chunk in chunks)
    assert all(chunk.section == "Overview" for chunk in chunks)
    assert chunks[0].start_char == 120
    assert chunks[0].end_char > chunks[0].start_char


def test_chunking_skips_empty_segments_and_assigns_stable_indexes() -> None:
    chunks = chunk_segments([TextSegment("  "), TextSegment("One two three.", page_number=1)])
    assert [chunk.chunk_index for chunk in chunks] == [0]
    assert chunks[0].text == "One two three."


def test_chunking_rejects_invalid_overlap() -> None:
    with pytest.raises(ValueError):
        chunk_segments([TextSegment("text")], chunk_size=10, overlap=10)
