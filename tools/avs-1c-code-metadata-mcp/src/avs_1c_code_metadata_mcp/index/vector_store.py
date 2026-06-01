"""Chroma persistent vector store under INDEX_PATH/vectors/chroma (TZ §11)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from avs_1c_code_metadata_mcp.embeddings.client import EmbeddingClient

logger = logging.getLogger(__name__)

_COLLECTION_METADATA = "metadata_objects"
_COLLECTION_BSL = "bsl_modules"
_CHROMA_SUBDIR = "chroma"


class VectorStore:
    """
    One Chroma collection per index kind:
    - metadata_objects: id = full_name (one vector per .mdo object)
    - bsl_modules: id = module_path (one vector per .bsl module)
    """

    def __init__(
        self,
        vectors_path: Path,
        embedding_client: EmbeddingClient | None,
    ) -> None:
        self._vectors_path = vectors_path
        self._client = embedding_client
        self._chroma_path = vectors_path / _CHROMA_SUBDIR
        self._meta_coll = None
        self._bsl_coll = None

        if embedding_client is None:
            return

        import chromadb

        self._vectors_path.mkdir(parents=True, exist_ok=True)
        chroma = chromadb.PersistentClient(path=str(self._chroma_path))
        self._meta_coll = chroma.get_or_create_collection(
            name=_COLLECTION_METADATA,
            metadata={"hnsw:space": "cosine"},
        )
        self._bsl_coll = chroma.get_or_create_collection(
            name=_COLLECTION_BSL,
            metadata={"hnsw:space": "cosine"},
        )

    @property
    def enabled(self) -> bool:
        return self._client is not None and self._meta_coll is not None

    @property
    def embedding_model(self) -> str | None:
        return self._client.model if self._client else None

    def vector_count(self) -> int:
        if not self.enabled:
            return 0
        assert self._meta_coll is not None and self._bsl_coll is not None
        return int(self._meta_coll.count()) + int(self._bsl_coll.count())

    def metadata_count(self) -> int:
        if not self.enabled or self._meta_coll is None:
            return 0
        return int(self._meta_coll.count())

    def bsl_count(self) -> int:
        if not self.enabled or self._bsl_coll is None:
            return 0
        return int(self._bsl_coll.count())

    def clear(self) -> None:
        if not self.enabled:
            return
        import chromadb

        chroma = chromadb.PersistentClient(path=str(self._chroma_path))
        for name in (_COLLECTION_METADATA, _COLLECTION_BSL):
            try:
                chroma.delete_collection(name)
            except (ValueError, Exception):
                pass
        self._meta_coll = chroma.get_or_create_collection(
            name=_COLLECTION_METADATA,
            metadata={"hnsw:space": "cosine"},
        )
        self._bsl_coll = chroma.get_or_create_collection(
            name=_COLLECTION_BSL,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert_metadata(
        self,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        self._upsert(self._meta_coll, ids, documents, metadatas)

    def upsert_bsl(
        self,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        self._upsert(self._bsl_coll, ids, documents, metadatas)

    def delete_metadata(self, ids: list[str]) -> None:
        self._delete(self._meta_coll, ids)

    def delete_bsl(self, ids: list[str]) -> None:
        self._delete(self._bsl_coll, ids)

    def search_metadata(
        self,
        query: str,
        *,
        limit: int,
    ) -> list[dict[str, Any]]:
        return self._search(self._meta_coll, query, limit=limit, id_key="full_name")

    def search_bsl(
        self,
        query: str,
        *,
        limit: int,
    ) -> list[dict[str, Any]]:
        return self._search(self._bsl_coll, query, limit=limit, id_key="vector_id")

    def _upsert(
        self,
        collection: Any,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        if not self.enabled or not ids or collection is None or self._client is None:
            return
        embeddings = self._client.embed(documents)
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    def _delete(self, collection: Any, ids: list[str]) -> None:
        if not self.enabled or not ids or collection is None:
            return
        collection.delete(ids=ids)

    def _search(
        self,
        collection: Any,
        query: str,
        *,
        limit: int,
        id_key: str,
    ) -> list[dict[str, Any]]:
        if not self.enabled or collection is None or self._client is None:
            return []
        q = query.strip()
        if not q:
            return []
        total = int(collection.count())
        if total == 0:
            return []
        query_vec = self._client.embed([q])[0]
        result = collection.query(
            query_embeddings=[query_vec],
            n_results=min(limit, total),
            include=["metadatas", "distances", "documents"],
        )
        ids = (result.get("ids") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        hits: list[dict[str, Any]] = []
        for idx, doc_id in enumerate(ids):
            dist = float(distances[idx]) if idx < len(distances) else 1.0
            meta = metadatas[idx] if idx < len(metadatas) else {}
            similarity = max(0.0, 1.0 - dist)
            hit = {
                id_key: doc_id,
                "vector_score": similarity,
                "vector_distance": dist,
            }
            if isinstance(meta, dict):
                hit.update(meta)
            if id_key == "vector_id" and "module_path" not in hit:
                hit["module_path"] = meta.get("module_path", "") if isinstance(meta, dict) else ""
            if idx < len(documents) and documents[idx]:
                hit["document"] = documents[idx]
            hits.append(hit)
        return hits
