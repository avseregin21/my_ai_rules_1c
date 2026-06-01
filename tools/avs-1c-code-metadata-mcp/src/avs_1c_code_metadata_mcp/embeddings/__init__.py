"""OpenAI-compatible embedding clients."""

from avs_1c_code_metadata_mcp.embeddings.client import (
    EmbeddingClient,
    OpenAIEmbeddingClient,
    create_embedding_client,
)
from avs_1c_code_metadata_mcp.embeddings.config import EmbeddingSettings, load_embedding_settings
from avs_1c_code_metadata_mcp.embeddings.mock import MockEmbeddingClient

__all__ = [
    "EmbeddingClient",
    "OpenAIEmbeddingClient",
    "MockEmbeddingClient",
    "create_embedding_client",
    "EmbeddingSettings",
    "load_embedding_settings",
]
