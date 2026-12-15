import uuid

import pytest

from app.services.retrieval import RetrievedChunk, rerank_chunks


def chunk(index: int) -> RetrievedChunk:
    return RetrievedChunk(uuid.UUID(int=index + 1), uuid.UUID(int=100), f"chunk {index}", 1.0, None, None, None)


def test_rerank_chunks_preserves_provider_order() -> None:
    candidates = [chunk(0), chunk(1), chunk(2)]
    ranked = rerank_chunks(candidates, [2, 0], 2)
    assert [item.content for item in ranked] == ["chunk 2", "chunk 0"]


@pytest.mark.parametrize("indices", [[0, 0], [-1], [3]])
def test_rerank_chunks_rejects_invalid_indices(indices: list[int]) -> None:
    with pytest.raises(ValueError):
        rerank_chunks([chunk(0), chunk(1)], indices, 5)
