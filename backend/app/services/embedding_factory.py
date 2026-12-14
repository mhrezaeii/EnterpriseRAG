from app.core.config import get_settings
from app.services.embeddings import EmbeddingProvider
from app.services.openai_compatible_embeddings import OpenAICompatibleEmbeddingProvider


def get_embedding_provider() -> EmbeddingProvider | None:
    settings = get_settings()
    if not settings.embedding_base_url or not settings.embedding_model:
        return None
    return OpenAICompatibleEmbeddingProvider(
        base_url=settings.embedding_base_url,
        model=settings.embedding_model,
        dimensions=settings.embedding_dimensions,
        api_key=settings.embedding_api_key,
        timeout=settings.embedding_timeout_seconds,
    )
