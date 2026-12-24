import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

import httpx

from app.core.config import Settings, get_settings
from app.core.observability import estimate_llm_cost_usd


class LLMConfigError(RuntimeError):
    """Raised when an LLM provider is missing required credentials."""


class LLMProviderError(RuntimeError):
    """Raised when an upstream LLM API fails or exceeds retries."""


@dataclass(frozen=True)
class LLMMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class LLMResponse:
    content: str
    provider: str
    model_name: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    estimated_cost_usd: float


class BaseLLMProvider(ABC):
    """Model-independent chat completion provider abstraction."""

    provider_name: str
    model_name: str

    @abstractmethod
    def generate(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> LLMResponse:
        """Generate a completion from structured chat messages."""


class GeminiLLMProvider(BaseLLMProvider):
    """Google Gemini generateContent REST API provider with retry and token observability."""

    provider_name = "gemini"

    def __init__(
        self,
        api_key: str,
        model_name: str = "gemini-2.5-flash",
        timeout_seconds: int = 45,
        max_retries: int = 3,
    ) -> None:
        if not api_key:
            raise LLMConfigError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in .env "
                "or switch LLM_PROVIDER."
            )
        self._api_key = api_key
        self.model_name = model_name
        self._timeout = timeout_seconds
        self._max_retries = max_retries

    def generate(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> LLMResponse:
        system_parts = [m.content for m in messages if m.role == "system"]
        contents = [
            {
                "role": "model" if m.role == "assistant" else "user",
                "parts": [{"text": m.content}],
            }
            for m in messages
            if m.role != "system"
        ]
        body: dict = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        if system_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent"
        )
        headers = {"x-goog-api-key": self._api_key}

        start = time.perf_counter()
        data = _post_json_with_retry(
            url=url,
            headers=headers,
            body=body,
            timeout=self._timeout,
            max_retries=self._max_retries,
            provider_label="Gemini",
        )
        latency_ms = int((time.perf_counter() - start) * 1000)

        candidates = data.get("candidates") or []
        if not candidates:
            raise LLMProviderError("Gemini returned no completion candidates.")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(str(p.get("text", "")) for p in parts).strip()
        if not text:
            raise LLMProviderError("Gemini returned an empty completion.")

        usage = data.get("usageMetadata") or {}
        prompt_tokens = int(usage.get("promptTokenCount", 0))
        completion_tokens = int(usage.get("candidatesTokenCount", 0))
        cost = estimate_llm_cost_usd(self.model_name, prompt_tokens, completion_tokens)

        return LLMResponse(
            content=text,
            provider=self.provider_name,
            model_name=self.model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            estimated_cost_usd=cost,
        )


class OpenAILLMProvider(BaseLLMProvider):
    """OpenAI Chat Completions REST API provider with retry and token observability."""

    provider_name = "openai"

    def __init__(
        self,
        api_key: str,
        model_name: str = "gpt-4o-mini",
        timeout_seconds: int = 45,
        max_retries: int = 3,
    ) -> None:
        if not api_key:
            raise LLMConfigError(
                "OPENAI_API_KEY is not configured. Set OPENAI_API_KEY in .env "
                "or switch LLM_PROVIDER."
            )
        self._api_key = api_key
        self.model_name = model_name
        self._timeout = timeout_seconds
        self._max_retries = max_retries

    def generate(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> LLMResponse:
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {self._api_key}"}
        body = {
            "model": self.model_name,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        start = time.perf_counter()
        data = _post_json_with_retry(
            url=url,
            headers=headers,
            body=body,
            timeout=self._timeout,
            max_retries=self._max_retries,
            provider_label="OpenAI",
        )
        latency_ms = int((time.perf_counter() - start) * 1000)

        choices = data.get("choices") or []
        if not choices:
            raise LLMProviderError("OpenAI returned no completion choices.")
        text = str(choices[0].get("message", {}).get("content", "")).strip()
        if not text:
            raise LLMProviderError("OpenAI returned an empty completion.")

        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens", 0))
        completion_tokens = int(usage.get("completion_tokens", 0))
        cost = estimate_llm_cost_usd(self.model_name, prompt_tokens, completion_tokens)

        return LLMResponse(
            content=text,
            provider=self.provider_name,
            model_name=self.model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            estimated_cost_usd=cost,
        )


def _post_json_with_retry(
    url: str,
    headers: dict[str, str],
    body: dict,
    timeout: int,
    max_retries: int,
    provider_label: str,
) -> dict:
    last_error = "unknown error"
    for attempt in range(max_retries):
        try:
            with httpx.Client(timeout=float(timeout)) as client:
                resp = client.post(url, headers=headers, json=body)
            if resp.status_code == 200:
                return resp.json()
            last_error = f"HTTP {resp.status_code}"
            if resp.status_code not in {429, 500, 502, 503, 504}:
                break
        except httpx.HTTPError as exc:
            last_error = str(exc)
        time.sleep(min(2**attempt, 8))
    raise LLMProviderError(f"{provider_label} API request failed: {last_error}")


def get_llm_provider(settings: Settings | None = None) -> BaseLLMProvider:
    """Instantiate configured LLM provider from Settings."""
    cfg = settings or get_settings()
    provider = cfg.LLM_PROVIDER.lower().strip()
    if provider == "gemini":
        return GeminiLLMProvider(
            api_key=cfg.GEMINI_API_KEY,
            model_name=cfg.GEMINI_MODEL,
            timeout_seconds=cfg.LLM_TIMEOUT_SECONDS,
        )
    if provider == "openai":
        return OpenAILLMProvider(
            api_key=cfg.OPENAI_API_KEY,
            model_name=cfg.OPENAI_MODEL,
            timeout_seconds=cfg.LLM_TIMEOUT_SECONDS,
        )
    raise LLMConfigError(f"Unsupported LLM_PROVIDER: '{cfg.LLM_PROVIDER}'")
