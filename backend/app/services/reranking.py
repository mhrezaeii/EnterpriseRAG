from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RerankResult:
    index: int
    relevance_score: float


class Reranker(ABC):
    """Provider-neutral query/document relevance reranking contract."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    async def rerank(self, *, query: str, documents: list[str], top_n: int) -> list[RerankResult]:
        raise NotImplementedError
