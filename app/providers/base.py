"""Provider interface for swappable LLM integrations."""

from typing import Protocol


class LLMProvider(Protocol):
    """Minimal contract for JSON-capable language model providers."""

    @property
    def model_name(self) -> str:
        """Return the model identifier used for logging and provenance."""
        ...

    async def generate_json(
        self,
        *,
        prompt: str,
        system_instruction: str,
        timeout_seconds: int = 30,
    ) -> str:
        """Generate a raw JSON string response for the given prompt."""
        ...
