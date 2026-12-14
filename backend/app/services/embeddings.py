from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EmbeddingResult:
    vector: list[float]
    model: str


class EmbeddingProvider(ABC):
    """Provider-neutral contract. Implementations must return finite, fixed-dimension vectors."""

    @property
    @abstractmethod
    def dimensions(self) -> int:
        raise NotImplementedError

    @property
    @abstractmethod
    def model_name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    async def embed_documents(self, texts: list[str]) -> list[EmbeddingResult]:
        raise NotImplementedError

    @abstractmethod
    async def embed_query(self, text: str) -> EmbeddingResult:
        raise NotImplementedError


def validate_embedding(result: EmbeddingResult, expected_dimensions: int) -> None:
    if len(result.vector) != expected_dimensions:
        raise ValueError(f"Expected {expected_dimensions} embedding dimensions, got {len(result.vector)}")
    if any(not isinstance(value, (int, float)) or not __import__("math").isfinite(value) for value in result.vector):
        raise ValueError("Embedding contains a non-finite or non-numeric value")
