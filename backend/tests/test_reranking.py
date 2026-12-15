import uuid
import pytest
from app.services.retrieval import RetrievedChunk, rerank_chunks

def chunk(i):
    return RetrievedChunk(uuid.UUID(int=i+1), uuid.UUID(int=100), f"chunk {i}", 1.0, None, None, None)

def test_rerank_chunks_preserves_provider_order():
    assert [x.content for x in rerank_chunks([chunk(0),chunk(1),chunk(2)],[2,0],2)] == ["chunk 2","chunk 0"]

@pytest.mark.parametrize("indices", [[0,0],[-1],[3]])
def test_rerank_chunks_rejects_invalid_indices(indices):
    with pytest.raises(ValueError):
        rerank_chunks([chunk(0),chunk(1)],indices,5)
