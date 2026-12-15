from abc import ABC, abstractmethod


class GenerationProvider(ABC):
    """Provider-neutral contract for grounded text generation."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    async def generate(self, *, system_prompt: str, user_prompt: str) -> str:
        raise NotImplementedError
