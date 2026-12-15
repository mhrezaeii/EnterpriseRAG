import math

import httpx

from app.services.reranking import RerankResult, Reranker


class CohereCompatibleReranker(Reranker):
    """Adapter for Cohere-compatible POST /rerank endpoints."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._timeout = timeout

    @property
    def model_name(self) -> str:
        return self._model

    async def rerank(self, *, query: str, documents: list[str], top_n: int) -> list[RerankResult]:
        if not documents or top_n <= 0:
            return []
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(
                f"{self._base_url}/rerank",
                json={
                    "model": self._model,
                    "query": query,
                    "documents": documents,
                    "top_n": min(top_n, len(documents)),
                },
                headers=headers,
            )
            response.raise_for_status()
            body = response.json()
        results = body.get("results") if isinstance(body, dict) else None
        if not isinstance(results, list):
            raise ValueError("Reranker returned malformed results")
        parsed, seen = [], set()
        for item in results:
            if not isinstance(item, dict):
                raise ValueError("Malformed reranker result")
            index, score = item.get("index"), item.get("relevance_score")
            if (
                isinstance(index, bool)
                or not isinstance(index, int)
                or not 0 <= index < len(documents)
                or index in seen
            ):
                raise ValueError("Reranker returned invalid or duplicate document index")
            if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
                raise ValueError("Reranker returned invalid relevance score")
            seen.add(index)
            parsed.append(RerankResult(index, float(score)))
        return sorted(parsed, key=lambda result: result.relevance_score, reverse=True)[:top_n]
