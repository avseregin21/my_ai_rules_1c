"""Deterministic mock embeddings for unit tests."""

from __future__ import annotations

import hashlib
import math

from avs_1c_code_metadata_mcp.embeddings.client import EmbeddingClient

_MOCK_DIM = 64


class MockEmbeddingClient(EmbeddingClient):
    def __init__(self, model: str = "mock-embed") -> None:
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [_vector_from_text(t) for t in texts]


def _vector_from_text(text: str) -> list[float]:
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    raw = [((digest[i % len(digest)] / 255.0) * 2.0 - 1.0) for i in range(_MOCK_DIM)]
    norm = math.sqrt(sum(x * x for x in raw)) or 1.0
    return [x / norm for x in raw]
