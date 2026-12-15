from app.core.config import get_settings
from app.services.cohere_compatible_reranker import CohereCompatibleReranker
from app.services.reranking import Reranker


def get_reranker() -> Reranker | None:
    settings = get_settings()
    if not settings.reranker_base_url or not settings.reranker_model:
        return None
    return CohereCompatibleReranker(
        base_url=settings.reranker_base_url,
        model=settings.reranker_model,
        api_key=settings.reranker_api_key,
        timeout=settings.reranker_timeout_seconds,
    )
