import uuid
from types import SimpleNamespace

import pytest

from app.services.cohere_compatible_reranker import CohereCompatibleReranker
from app.services.retrieval import RetrievedChunk, rerank_chunks
from app.services.reranker_factory import get_reranker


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


@pytest.mark.asyncio
async def test_cohere_compatible_adapter_sorts_and_limits_results(monkeypatch) -> None:
    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "results": [
                    {"index": 1, "relevance_score": 0.4},
                    {"index": 0, "relevance_score": 0.9},
                ]
            }

    class Client:
        def __init__(self, timeout):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json, headers):
            captured.update({"url": url, "payload": json, "headers": headers})
            return Response()

    monkeypatch.setattr("app.services.cohere_compatible_reranker.httpx.AsyncClient", Client)
    adapter = CohereCompatibleReranker(
        base_url="https://reranker.example/v1/",
        model="rerank-test",
        api_key="secret",
        timeout=12,
    )
    results = await adapter.rerank(query="policy", documents=["first", "second"], top_n=1)

    assert [(item.index, item.relevance_score) for item in results] == [(0, 0.9)]
    assert captured["url"] == "https://reranker.example/v1/rerank"
    assert captured["payload"]["top_n"] == 1
    assert captured["headers"] == {"Authorization": "Bearer secret"}
    assert captured["timeout"] == 12


@pytest.mark.asyncio
async def test_cohere_compatible_adapter_returns_empty_for_empty_input(monkeypatch) -> None:
    def unexpected_client(**kwargs):
        raise AssertionError("HTTP client must not be created for empty input")

    monkeypatch.setattr("app.services.cohere_compatible_reranker.httpx.AsyncClient", unexpected_client)
    adapter = CohereCompatibleReranker(base_url="https://reranker.example", model="rerank-test")
    assert await adapter.rerank(query="policy", documents=[], top_n=5) == []


@pytest.mark.asyncio
async def test_cohere_compatible_adapter_rejects_duplicate_indices(monkeypatch) -> None:
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "results": [
                    {"index": 0, "relevance_score": 0.9},
                    {"index": 0, "relevance_score": 0.8},
                ]
            }

    class Client:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr("app.services.cohere_compatible_reranker.httpx.AsyncClient", Client)
    adapter = CohereCompatibleReranker(base_url="https://reranker.example", model="rerank-test")
    with pytest.raises(ValueError, match="invalid or duplicate"):
        await adapter.rerank(query="policy", documents=["first"], top_n=1)



def test_rerank_chunks_returns_empty_for_non_positive_limit() -> None:
    assert rerank_chunks([chunk(0)], [0], 0) == []


def test_reranker_factory_is_disabled_without_required_configuration(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.reranker_factory.get_settings",
        lambda: SimpleNamespace(
            reranker_base_url=None,
            reranker_model=None,
            reranker_api_key=None,
            reranker_timeout_seconds=30,
        ),
    )
    assert get_reranker() is None


def test_reranker_factory_builds_configured_provider(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.reranker_factory.get_settings",
        lambda: SimpleNamespace(
            reranker_base_url="https://reranker.example/v1",
            reranker_model="rerank-test",
            reranker_api_key="test-key",
            reranker_timeout_seconds=12,
        ),
    )

    provider = get_reranker()

    assert isinstance(provider, CohereCompatibleReranker)
    assert provider.model_name == "rerank-test"
    assert provider._base_url == "https://reranker.example/v1"
    assert provider._api_key == "test-key"
    assert provider._timeout == 12


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "results",
    [
        [{"index": True, "relevance_score": 0.9}],
        [{"index": 0, "relevance_score": float("nan")}],
        [{"index": 0, "relevance_score": "high"}],
        ["not-an-object"],
    ],
)
async def test_cohere_compatible_adapter_rejects_malformed_results(monkeypatch, results) -> None:
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"results": results}

    class Client:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr("app.services.cohere_compatible_reranker.httpx.AsyncClient", Client)
    adapter = CohereCompatibleReranker(base_url="https://reranker.example", model="rerank-test")

    with pytest.raises(ValueError):
        await adapter.rerank(query="policy", documents=["first"], top_n=1)
