"""Google Gemini implementation of the LLMProvider interface."""

import asyncio

from google import genai
from google.genai import types
from google.genai.errors import APIError

from app.core.exceptions import LLMProviderError


class GeminiProvider:
    """Adapter around the official google-genai SDK."""

    def __init__(self, *, api_key: str, model: str = "gemini-2.5-flash") -> None:
        if not api_key or not api_key.strip():
            raise LLMProviderError("GEMINI_API_KEY is not configured.")
        if not model or not model.strip():
            raise LLMProviderError("GEMINI_MODEL must be a non-empty string.")
        self._model = model.strip()
        self._client = genai.Client(api_key=api_key.strip())

    @property
    def model_name(self) -> str:
        return self._model

    def _call_sync(self, *, prompt: str, system_instruction: str) -> str:
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            temperature=0.0,
        )
        response = self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config=config,
        )
        if not response.text:
            raise LLMProviderError("Gemini returned an empty response.")
        return response.text

    async def generate_json(
        self,
        *,
        prompt: str,
        system_instruction: str,
        timeout_seconds: int = 30,
    ) -> str:
        """Execute Gemini JSON generation with timeout and standardized errors."""
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    self._call_sync,
                    prompt=prompt,
                    system_instruction=system_instruction,
                ),
                timeout=timeout_seconds,
            )
        except TimeoutError as exc:
            raise LLMProviderError(
                f"Gemini request timed out after {timeout_seconds} seconds."
            ) from exc
        except APIError as exc:
            raise LLMProviderError(f"Gemini API error: {exc.message}") from exc
        except LLMProviderError:
            raise
        except Exception as exc:
            raise LLMProviderError(f"Unexpected Gemini provider failure: {exc}") from exc
