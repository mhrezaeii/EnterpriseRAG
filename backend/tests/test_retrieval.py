import uuid

from app.services.retrieval import RetrievedChunk, reciprocal_rank_fusion


def item(value: int) -> RetrievedChunk:
    return RetrievedChunk(uuid.UUID(int=value), uuid.UUID(int=100 + value), f"chunk-{value}", 0.5, None, None, None)


def test_rrf_promotes_documents_ranked_well_by_both_retrievers() -> None:
    fused = reciprocal_rank_fusion([item(1), item(2)], [item(2), item(1)])
    assert fused[0].chunk_id == item(1).chunk_id or fused[0].chunk_id == item(2).chunk_id
    assert fused[0].score == fused[1].score


def test_rrf_deduplicates_results_within_each_ranked_list() -> None:
    fused = reciprocal_rank_fusion([item(1), item(1), item(2)], k=10)
    assert [result.chunk_id for result in fused] == [item(1).chunk_id, item(2).chunk_id]


def test_rrf_validates_parameters() -> None:
    try:
        reciprocal_rank_fusion(k=0)
    except ValueError:
        pass
    else:
        raise AssertionError("Expected invalid RRF parameters to fail")
