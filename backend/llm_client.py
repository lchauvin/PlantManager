"""Multi-provider LLM abstraction.

Supports Anthropic, OpenAI, and Ollama (via its OpenAI-compatible API).
Switch providers by setting LLM_PROVIDER in your .env file.
"""

import logging
from abc import ABC, abstractmethod

from .config import Settings

logger = logging.getLogger(__name__)

# Provider defaults
_DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-20250514",
    "openai": "gpt-4o",
    "ollama": "llama3",
}


class LLMClient(ABC):
    """Common interface for all LLM providers."""

    @abstractmethod
    def chat(self, system_prompt: str, user_prompt: str) -> str:
        """Send a chat request and return the response text."""


class AnthropicClient(LLMClient):
    def __init__(self, api_key: str, model: str) -> None:
        import anthropic
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model

    def chat(self, system_prompt: str, user_prompt: str) -> str:
        message = self._client.messages.create(
            model=self._model,
            max_tokens=512,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        text_parts = [block.text for block in message.content if getattr(block, "type", "") == "text"]
        if not text_parts:
            raise ValueError("Anthropic response did not include any text content")
        return "\n".join(text_parts).strip()


class OpenAIClient(LLMClient):
    def __init__(self, api_key: str, model: str, base_url: str | None = None) -> None:
        import openai
        kwargs: dict = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = openai.OpenAI(**kwargs)
        self._model = model

    def chat(self, system_prompt: str, user_prompt: str) -> str:
        response = self._client.chat.completions.create(
            model=self._model,
            max_tokens=512,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content or ""


def create_llm_client(settings: Settings) -> LLMClient:
    """Factory — returns the right LLMClient based on settings.llm_provider."""
    provider = settings.llm_provider
    model = settings.llm_model or _DEFAULT_MODELS[provider]

    logger.info("LLM provider: %s, model: %s", provider, model)

    if provider == "anthropic":
        if not settings.llm_api_key:
            raise ValueError("LLM_API_KEY is required for the anthropic provider")
        return AnthropicClient(api_key=settings.llm_api_key, model=model)

    if provider == "openai":
        if not settings.llm_api_key:
            raise ValueError("LLM_API_KEY is required for the openai provider")
        return OpenAIClient(api_key=settings.llm_api_key, model=model)

    if provider == "ollama":
        # Ollama exposes an OpenAI-compatible API — no real key needed
        return OpenAIClient(
            api_key="ollama",
            model=model,
            base_url=f"{settings.ollama_host.rstrip('/')}/v1",
        )

    raise ValueError(f"Unknown LLM provider: {provider!r}")
