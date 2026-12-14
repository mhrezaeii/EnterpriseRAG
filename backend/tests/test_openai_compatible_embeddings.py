import pytest

from app.services.openai_compatible_embeddings import OpenAICompatibleEmbeddingProvider


@pytest.mark.asyncio
async def test_embedding_provider_sorts_results_by_index(monkeypatch) -> None:
    provider = OpenAICompatibleEmbeddingProvider(base_url="http://localhost:9000/v1", model="test", dimensions=2)

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "data": [
                    {"index": 1, "embedding": [0.0, 1.0]},
                    {"index": 0, "embedding": [1.0, 0.0]},
                ]
            }

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr("app.services.openai_compatible_embeddings.httpx.AsyncClient", Client)
    result = await provider.embed_documents(["first", "second"])
    assert result[0].vector == [1.0, 0.0]
    assert result[1].vector == [0.0, 1.0]


@pytest.mark.asyncio
async def test_embedding_provider_rejects_wrong_dimensions(monkeypatch) -> None:
    provider = OpenAICompatibleEmbeddingProvider(base_url="http://localhost:9000/v1", model="test", dimensions=2)

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"index": 0, "embedding": [0.1]}]}

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr("app.services.openai_compatible_embeddings.httpx.AsyncClient", Client)
    with pytest.raises(ValueError, match="dimensions"):
        await provider.embed_query("hello")


@pytest.mark.asyncio
async def test_embedding_provider_batches_large_document_sets(monkeypatch) -> None:
    provider = OpenAICompatibleEmbeddingProvider(base_url="http://localhost:9000/v1", model="test", dimensions=2)
    batch_sizes = []

    class Response:
        def __init__(self, count):
            self.count = count

        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"index": i, "embedding": [1.0, 0.0]} for i in range(self.count)]}

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json, headers):
            batch_sizes.append(len(json["input"]))
            return Response(len(json["input"]))

    monkeypatch.setattr("app.services.openai_compatible_embeddings.httpx.AsyncClient", Client)
    result = await provider.embed_documents([f"text-{i}" for i in range(130)])
    assert len(result) == 130
    assert batch_sizes == [64, 64, 2]
