from abc import ABC, abstractmethod
from typing import Any, Optional

import httpx

from app.core.config import get_settings
from app.core.logging import configure_logging

logger = configure_logging()


class BaseLLMProvider(ABC):
    @abstractmethod
    async def generate(self, system_prompt: str, user_prompt: str) -> Optional[str]:
        raise NotImplementedError


class OllamaLLMProvider(BaseLLMProvider):
    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.OLLAMA_BASE_URL.rstrip("/")
        self.model = settings.LLM_MODEL

    async def generate(self, system_prompt: str, user_prompt: str) -> Optional[str]:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
                return (data.get("message") or {}).get("content")
        except Exception as exc:
            logger.info("Ollama provider unavailable: %s", exc)
            return None


class OpenAICompatibleProvider(BaseLLMProvider):
    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.OPENAI_BASE_URL.rstrip("/")
        self.api_key = settings.OPENAI_API_KEY
        self.model = settings.LLM_MODEL

    async def generate(self, system_prompt: str, user_prompt: str) -> Optional[str]:
        if not self.api_key:
            return None
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
        }
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                choices = data.get("choices", [])
                if choices:
                    return choices[0]["message"]["content"]
        except Exception as exc:
            logger.warning("OpenAI-compatible LLM request failed: %s", exc)
        return None


def get_llm_provider() -> BaseLLMProvider:
    settings = get_settings()
    provider = settings.LLM_PROVIDER.lower()
    if provider == "openai" and settings.OPENAI_API_KEY:
        return OpenAICompatibleProvider()
    if provider == "ollama":
        return OllamaLLMProvider()
    if settings.OPENAI_API_KEY:
        return OpenAICompatibleProvider()
    return OllamaLLMProvider()
