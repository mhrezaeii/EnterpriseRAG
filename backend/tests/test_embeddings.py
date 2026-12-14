import pytest

from app.services.embeddings import EmbeddingResult, validate_embedding


def test_embedding_validation_accepts_expected_finite_vector() -> None:
    validate_embedding(EmbeddingResult([0.1, 0.2], "test"), 2)


def test_embedding_validation_rejects_wrong_dimensions() -> None:
    with pytest.raises(ValueError, match="dimensions"):
        validate_embedding(EmbeddingResult([0.1], "test"), 2)


def test_embedding_validation_rejects_nan() -> None:
    with pytest.raises(ValueError, match="non-finite"):
        validate_embedding(EmbeddingResult([float("nan")], "test"), 1)
