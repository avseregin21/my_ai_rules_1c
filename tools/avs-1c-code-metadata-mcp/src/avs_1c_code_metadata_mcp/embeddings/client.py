"""OpenAI-compatible embeddings HTTP client with retries."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING
from urllib.parse import urljoin

import httpx

if TYPE_CHECKING:
    from avs_1c_code_metadata_mcp.embeddings.config import EmbeddingSettings

logger = logging.getLogger(__name__)


class EmbeddingClient(ABC):
    @property
    @abstractmethod
    def model(self) -> str:
        ...

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        ...


class OpenAIEmbeddingClient(EmbeddingClient):
    def __init__(
        self,
        *,
        api_base: str,
        api_key: str,
        model: str,
        timeout_sec: float = 120.0,
        batch_size: int = 32,
        max_retries: int = 3,
    ) -> None:
        self._api_base = api_base.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_sec
        self._batch_size = max(1, batch_size)
        self._max_retries = max(1, max_retries)

    @property
    def model(self) -> str:
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        out: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            chunk = texts[start : start + self._batch_size]
            out.extend(self._embed_batch(chunk))
        return out

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        url = urljoin(self._api_base + "/", "embeddings")
        payload = {"model": self._model, "input": texts}
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        last_exc: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
                items = data.get("data", [])
                if len(items) != len(texts):
                    raise RuntimeError(
                        f"Embedding API returned {len(items)} vectors for {len(texts)} inputs"
                    )
                ordered = sorted(items, key=lambda x: int(x.get("index", 0)))
                return [list(item["embedding"]) for item in ordered]
            except (httpx.HTTPError, RuntimeError, KeyError, TypeError) as exc:
                last_exc = exc
                wait = min(2.0**attempt, 30.0)
                logger.warning(
                    "Embedding request failed (attempt %s/%s): %s",
                    attempt + 1,
                    self._max_retries,
                    exc,
                )
                if attempt + 1 < self._max_retries:
                    time.sleep(wait)
        raise RuntimeError(f"Embedding API failed after {self._max_retries} attempts") from last_exc


def create_embedding_client(settings: EmbeddingSettings) -> EmbeddingClient | None:
    if not settings.enabled:
        return None
    assert settings.api_base is not None
    assert settings.api_key is not None
    return OpenAIEmbeddingClient(
        api_base=settings.api_base,
        api_key=settings.api_key,
        model=settings.model,
        timeout_sec=settings.timeout_sec,
        batch_size=settings.batch_size,
        max_retries=settings.max_retries,
    )
