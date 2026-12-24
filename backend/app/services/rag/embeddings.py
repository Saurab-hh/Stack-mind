import hashlib
import math
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import lru_cache

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger("stackmind.embeddings")


class EmbeddingProviderError(RuntimeError):
    """Raised when an embedding provider fails or exceeds retries."""


@dataclass(frozen=True)
class EmbeddingConfig:
    provider: str
    model_name: str
    model_version: str
    batch_size: int

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "model_name": self.model_name,
            "model_version": self.model_version,
            "batch_size": self.batch_size,
        }


class BaseEmbeddingProvider(ABC):
    """Configurable batch embedding provider interface."""

    config: EmbeddingConfig

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate dense embeddings for a list of document chunks."""

    def embed_query(self, text: str) -> list[float]:
        """Generate a dense embedding for a single query string."""
        results = self.embed_documents([text])
        return results[0]


@lru_cache(maxsize=2)
def _load_fastembed_model(model_name: str):
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=model_name)


class LocalFastEmbedProvider(BaseEmbeddingProvider):
    """CPU-friendly local ONNX embedding provider using FastEmbed."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-small-en-v1.5",
        model_version: str = "1.5",
        batch_size: int = 32,
    ) -> None:
        self.config = EmbeddingConfig(
            provider="local",
            model_name=model_name,
            model_version=model_version,
            batch_size=batch_size,
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            model = _load_fastembed_model(self.config.model_name)
            vectors = list(model.embed(texts, batch_size=self.config.batch_size))
            return [vec.tolist() if hasattr(vec, "tolist") else list(vec) for vec in vectors]
        except Exception as exc:
            raise EmbeddingProviderError(f"Local embedding generation failed: {exc}") from exc


class GeminiEmbeddingProvider(BaseEmbeddingProvider):
    """Google Gemini Embeddings API provider with exponential backoff retries."""

    def __init__(
        self,
        api_key: str,
        model_name: str = "text-embedding-004",
        model_version: str = "v1",
        batch_size: int = 32,
        max_retries: int = 3,
    ) -> None:
        if not api_key:
            raise EmbeddingProviderError(
                "GEMINI_API_KEY is required when EMBEDDING_PROVIDER=gemini"
            )
        self._api_key = api_key
        self._max_retries = max_retries
        self.config = EmbeddingConfig(
            provider="gemini",
            model_name=model_name,
            model_version=model_version,
            batch_size=batch_size,
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        embeddings: list[list[float]] = []
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.config.model_name}:batchEmbedContents"
        )
        for i in range(0, len(texts), self.config.batch_size):
            batch = texts[i : i + self.config.batch_size]
            body = {
                "requests": [
                    {
                        "model": f"models/{self.config.model_name}",
                        "content": {"parts": [{"text": t}]},
                    }
                    for t in batch
                ]
            }
            data = self._post_with_retry(url, headers={"x-goog-api-key": self._api_key}, json=body)
            for item in data.get("embeddings", []):
                embeddings.append(item["values"])
        return embeddings

    def _post_with_retry(self, url: str, headers: dict, json: dict) -> dict:
        last_err = "unknown error"
        for attempt in range(self._max_retries):
            try:
                with httpx.Client(timeout=30.0) as client:
                    resp = client.post(url, headers=headers, json=json)
                if resp.status_code == 200:
                    return resp.json()
                last_err = f"HTTP {resp.status_code}"
                if resp.status_code not in {429, 500, 502, 503, 504}:
                    break
            except httpx.HTTPError as exc:
                last_err = str(exc)
            time.sleep(min(2**attempt, 8))
        raise EmbeddingProviderError(f"Gemini embedding API failed: {last_err}")


class OpenAIEmbeddingProvider(BaseEmbeddingProvider):
    """OpenAI Embeddings API provider with exponential backoff retries."""

    def __init__(
        self,
        api_key: str,
        model_name: str = "text-embedding-3-small",
        model_version: str = "v1",
        batch_size: int = 32,
        max_retries: int = 3,
    ) -> None:
        if not api_key:
            raise EmbeddingProviderError(
                "OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai"
            )
        self._api_key = api_key
        self._max_retries = max_retries
        self.config = EmbeddingConfig(
            provider="openai",
            model_name=model_name,
            model_version=model_version,
            batch_size=batch_size,
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        embeddings: list[list[float]] = []
        url = "https://api.openai.com/v1/embeddings"
        headers = {"Authorization": f"Bearer {self._api_key}"}
        for i in range(0, len(texts), self.config.batch_size):
            batch = texts[i : i + self.config.batch_size]
            body = {"model": self.config.model_name, "input": batch}
            data = self._post_with_retry(url, headers=headers, json=body)
            sorted_items = sorted(data.get("data", []), key=lambda x: x["index"])
            for item in sorted_items:
                embeddings.append(item["embedding"])
        return embeddings

    def _post_with_retry(self, url: str, headers: dict, json: dict) -> dict:
        last_err = "unknown error"
        for attempt in range(self._max_retries):
            try:
                with httpx.Client(timeout=30.0) as client:
                    resp = client.post(url, headers=headers, json=json)
                if resp.status_code == 200:
                    return resp.json()
                last_err = f"HTTP {resp.status_code}"
                if resp.status_code not in {429, 500, 502, 503, 504}:
                    break
            except httpx.HTTPError as exc:
                last_err = str(exc)
            time.sleep(min(2**attempt, 8))
        raise EmbeddingProviderError(f"OpenAI embedding API failed: {last_err}")


class DeterministicHashEmbeddingProvider(BaseEmbeddingProvider):
    """Lightweight deterministic vector projection for offline unit/CI tests."""

    def __init__(self, dim: int = 64) -> None:
        self._dim = dim
        self.config = EmbeddingConfig(
            provider="hash_test",
            model_name=f"sha256-bow-{dim}",
            model_version="1.0",
            batch_size=64,
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self._dim
            tokens = [tok for tok in text.lower().split() if tok]
            for tok in tokens:
                digest = hashlib.sha256(tok.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "big") % self._dim
                sign = 1.0 if digest[4] % 2 == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


def get_embedding_provider(settings: Settings | None = None) -> BaseEmbeddingProvider:
    """Instantiate configured embedding provider from Settings."""
    cfg = settings or get_settings()
    provider = cfg.EMBEDDING_PROVIDER.lower().strip()
    if provider == "local":
        return LocalFastEmbedProvider(
            model_name=cfg.LOCAL_EMBEDDING_MODEL,
            model_version=cfg.EMBEDDING_MODEL_VERSION,
            batch_size=cfg.EMBEDDING_BATCH_SIZE,
        )
    if provider == "gemini":
        return GeminiEmbeddingProvider(
            api_key=cfg.GEMINI_API_KEY,
            model_name=cfg.GEMINI_EMBEDDING_MODEL,
            batch_size=cfg.EMBEDDING_BATCH_SIZE,
        )
    if provider == "openai":
        return OpenAIEmbeddingProvider(
            api_key=cfg.OPENAI_API_KEY,
            model_name=cfg.OPENAI_EMBEDDING_MODEL,
            batch_size=cfg.EMBEDDING_BATCH_SIZE,
        )
    if provider == "hash_test":
        return DeterministicHashEmbeddingProvider()
    raise EmbeddingProviderError(f"Unsupported EMBEDDING_PROVIDER: '{cfg.EMBEDDING_PROVIDER}'")
