"""Embedding API settings from environment (TZ §11)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class EmbeddingSettings:
    api_base: str | None
    api_key: str | None
    model: str
    timeout_sec: float
    batch_size: int
    max_retries: int

    @property
    def enabled(self) -> bool:
        return bool(self.api_base and self.api_key and self.model)


def load_embedding_settings() -> EmbeddingSettings:
    api_base = os.environ.get("OPENAI_API_BASE", "").strip() or None
    api_key = os.environ.get("OPENAI_API_KEY", "").strip() or None
    model = os.environ.get("OPENAI_MODEL", "").strip() or "text-embedding-3-small"
    timeout = float(os.environ.get("OPENAI_EMBED_TIMEOUT", "120"))
    batch_size = int(os.environ.get("OPENAI_EMBED_BATCH_SIZE", "32"))
    max_retries = int(os.environ.get("OPENAI_EMBED_MAX_RETRIES", "3"))
    return EmbeddingSettings(
        api_base=api_base,
        api_key=api_key,
        model=model,
        timeout_sec=timeout,
        batch_size=max(1, batch_size),
        max_retries=max(1, max_retries),
    )
