from __future__ import annotations

import httpx

from app.services.embeddings import EmbeddingProvider, EmbeddingResult, validate_embedding


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    """Adapter for OpenAI-compatible /embeddings endpoints (local or hosted)."""

    def __init__(
        self, *, base_url: str, model: str, dimensions: int, api_key: str | None = None, timeout: float = 30.0
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._dimensions = dimensions
        self._api_key = api_key
        self._timeout = timeout

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def model_name(self) -> str:
        return self._model

    async def _embed(self, inputs: list[str]) -> list[EmbeddingResult]:
        if not inputs:
            return []
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        payload: dict[str, object] = {"model": self._model, "input": inputs}
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(f"{self._base_url}/embeddings", json=payload, headers=headers)
            response.raise_for_status()
            body = response.json()
        rows = body.get("data") if isinstance(body, dict) else None
        if not isinstance(rows, list) or len(rows) != len(inputs):
            raise ValueError("Embedding provider returned an unexpected number of vectors")
        ordered: list[tuple[int, EmbeddingResult]] = []
        for fallback_index, row in enumerate(rows):
            if not isinstance(row, dict) or not isinstance(row.get("embedding"), list):
                raise ValueError("Embedding provider returned a malformed vector")
            result = EmbeddingResult(vector=row["embedding"], model=self._model)
            validate_embedding(result, self._dimensions)
            index = row.get("index", fallback_index)
            if not isinstance(index, int) or index < 0 or index >= len(inputs):
                raise ValueError("Embedding provider returned an invalid vector index")
            ordered.append((index, result))
        ordered.sort(key=lambda pair: pair[0])
        if [index for index, _ in ordered] != list(range(len(inputs))):
            raise ValueError("Embedding provider returned duplicate or missing vector indexes")
        return [result for _, result in ordered]

    async def embed_documents(self, texts: list[str]) -> list[EmbeddingResult]:
        results: list[EmbeddingResult] = []
        batch_size = 64
        for offset in range(0, len(texts), batch_size):
            results.extend(await self._embed(texts[offset : offset + batch_size]))
        return results

    async def embed_query(self, text: str) -> EmbeddingResult:
        return (await self._embed([text]))[0]
