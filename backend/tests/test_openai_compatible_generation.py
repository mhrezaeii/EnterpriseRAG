import pytest

from app.services.openai_compatible_generation import OpenAICompatibleGenerationProvider


@pytest.mark.asyncio
async def test_generation_provider_uses_chat_completions_contract(monkeypatch) -> None:
    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": '{"answer":"grounded","citations":["S1"],"abstained":false}'}}]}

    class Client:
        def __init__(self, *args, **kwargs):
            captured["timeout"] = kwargs["timeout"]

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json, headers):
            captured.update(url=url, payload=json, headers=headers)
            return Response()

    monkeypatch.setattr("app.services.openai_compatible_generation.httpx.AsyncClient", Client)
    provider = OpenAICompatibleGenerationProvider(
        base_url="https://llm.example/v1/",
        model="local-instruct",
        api_key="test-key",
        timeout=12,
        max_output_tokens=500,
    )
    output = await provider.generate(system_prompt="system", user_prompt="question")
    assert output.startswith('{"answer"')
    assert captured["url"] == "https://llm.example/v1/chat/completions"
    assert captured["payload"]["model"] == "local-instruct"
    assert captured["payload"]["max_tokens"] == 500
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["timeout"] == 12


@pytest.mark.asyncio
async def test_generation_provider_rejects_malformed_completion(monkeypatch) -> None:
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": []}

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr("app.services.openai_compatible_generation.httpx.AsyncClient", Client)
    provider = OpenAICompatibleGenerationProvider(base_url="http://localhost:9000/v1", model="test")
    with pytest.raises(ValueError, match="completion choices"):
        await provider.generate(system_prompt="system", user_prompt="question")
