from functools import lru_cache

from app.core.config import get_settings
from app.services.generation import GenerationProvider
from app.services.openai_compatible_generation import OpenAICompatibleGenerationProvider


@lru_cache
def get_generation_provider() -> GenerationProvider | None:
    settings = get_settings()
    if settings.generation_base_url is None and settings.generation_model is None:
        return None
    if not settings.generation_base_url or not settings.generation_model:
        raise ValueError("Both GENERATION_BASE_URL and GENERATION_MODEL are required")
    return OpenAICompatibleGenerationProvider(
        base_url=settings.generation_base_url,
        model=settings.generation_model,
        api_key=settings.generation_api_key,
        timeout=settings.generation_timeout_seconds,
        max_output_tokens=settings.generation_max_output_tokens,
    )
