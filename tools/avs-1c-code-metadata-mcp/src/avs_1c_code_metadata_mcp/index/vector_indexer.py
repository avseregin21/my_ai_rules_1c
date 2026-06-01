"""Vector index: metadata object + BSL procedure/function per vector (variant C)."""

from __future__ import annotations

import logging
from pathlib import Path

from avs_1c_code_metadata_mcp.bsl.routine_chunks import routines_for_embedding
from avs_1c_code_metadata_mcp.embeddings.text import metadata_embed_text
from avs_1c_code_metadata_mcp.index.bsl_store import BslStore, MAX_MODULE_BYTES
from avs_1c_code_metadata_mcp.index.store import MetadataStore
from avs_1c_code_metadata_mcp.index.vector_store import VectorStore
from avs_1c_code_metadata_mcp.mdo.parser import parse_mdo_file

logger = logging.getLogger(__name__)

_UPSERT_BATCH = 64


class VectorIndexer:
    def __init__(
        self,
        source_root: Path,
        metadata_store: MetadataStore,
        bsl_store: BslStore,
        vector_store: VectorStore,
    ) -> None:
        self.source_root = source_root.resolve()
        self.metadata_store = metadata_store
        self.bsl_store = bsl_store
        self.vector_store = vector_store

    @property
    def available(self) -> bool:
        return self.vector_store.enabled

    def full_reindex(self) -> dict:
        if not self.available:
            return {
                "status": "skipped",
                "reason": "embeddings disabled (set OPENAI_API_BASE, OPENAI_API_KEY, OPENAI_MODEL)",
                "metadata_vectors": 0,
                "bsl_vectors": 0,
            }

        self.vector_store.clear()
        meta_stats = self._index_all_metadata()
        bsl_stats = self._index_all_bsl_routines()
        return {
            "status": "ok",
            "metadata_vectors": meta_stats["indexed"],
            "bsl_vectors": bsl_stats["indexed"],
            "metadata_errors": meta_stats.get("errors", 0),
            "bsl_errors": bsl_stats.get("errors", 0),
            "vector_count": self.vector_store.vector_count(),
        }

    def incremental_delete_vectors(
        self,
        *,
        mdo_deleted_rel: list[str],
        bsl_deleted_rel: list[str],
    ) -> dict:
        """Remove vectors before FTS deletes rows (call from coordinator first)."""
        if not self.available:
            return {"status": "skipped"}

        meta_deleted = 0
        bsl_deleted = 0

        for rel in mdo_deleted_rel:
            mdo_abs = str((self.source_root / rel).resolve())
            full_name = self.metadata_store.get_full_name_by_mdo_path(mdo_abs)
            if full_name:
                self.vector_store.delete_metadata([full_name])
                meta_deleted += 1

        for rel in bsl_deleted_rel:
            ids = self.bsl_store.list_routine_vector_ids(rel)
            if ids:
                self.vector_store.delete_bsl(ids)
                bsl_deleted += len(ids)

        return {
            "metadata_deleted": meta_deleted,
            "bsl_routines_deleted": bsl_deleted,
        }

    def apply_incremental_upserts(
        self,
        *,
        mdo_changed_rel: list[str],
        bsl_changed_rel: list[str],
    ) -> dict:
        """Upsert vectors after FTS incremental (changed files only)."""
        if not self.available:
            return {"status": "skipped", "reason": "embeddings disabled"}

        meta_indexed = 0
        bsl_routines_indexed = 0

        seen_mdo: set[str] = set()
        for rel in mdo_changed_rel:
            if rel in seen_mdo:
                continue
            seen_mdo.add(rel)
            path = self.source_root / rel
            if path.is_file() and self._index_one_mdo(path):
                meta_indexed += 1

        seen_bsl: set[str] = set()
        for rel in bsl_changed_rel:
            if rel in seen_bsl:
                continue
            seen_bsl.add(rel)
            path = self.source_root / rel
            if path.is_file():
                count = self._index_one_bsl_module(path)
                bsl_routines_indexed += count

        return {
            "status": "ok",
            "metadata_indexed": meta_indexed,
            "bsl_routines_indexed": bsl_routines_indexed,
            "vector_count": self.vector_store.vector_count(),
        }

    def _index_all_metadata(self) -> dict:
        rows = self.metadata_store.list_for_embedding()
        indexed = 0
        errors = 0
        for batch_start in range(0, len(rows), _UPSERT_BATCH):
            batch = rows[batch_start : batch_start + _UPSERT_BATCH]
            try:
                self._upsert_metadata_batch(batch)
                indexed += len(batch)
            except Exception as exc:
                logger.warning("Metadata vector batch failed: %s", exc)
                errors += len(batch)
        return {"indexed": indexed, "errors": errors}

    def _index_all_bsl_routines(self) -> dict:
        rows = self.bsl_store.list_routines_for_embedding()
        indexed = 0
        errors = 0
        for batch_start in range(0, len(rows), _UPSERT_BATCH):
            batch = rows[batch_start : batch_start + _UPSERT_BATCH]
            try:
                self._upsert_bsl_routine_batch(batch)
                indexed += len(batch)
            except Exception as exc:
                logger.warning("BSL vector batch failed: %s", exc)
                errors += len(batch)
        return {"indexed": indexed, "errors": errors}

    def _index_one_mdo(self, mdo_path: Path) -> bool:
        try:
            obj = parse_mdo_file(mdo_path, self.source_root)
            if obj is None:
                return False
            text = metadata_embed_text(
                full_name=obj.full_name,
                name=obj.name,
                synonym=obj.synonym,
                comment=obj.comment,
                explanation=obj.explanation,
            )
            self.vector_store.upsert_metadata(
                ids=[obj.full_name],
                documents=[text],
                metadatas=[
                    {
                        "full_name": obj.full_name,
                        "object_type": obj.object_type,
                        "mdo_path": obj.mdo_path,
                    }
                ],
            )
            return True
        except Exception as exc:
            logger.warning("Vector index mdo %s: %s", mdo_path, exc)
            return False

    def _index_one_bsl_module(self, bsl_path: Path) -> int:
        try:
            if bsl_path.stat().st_size > MAX_MODULE_BYTES:
                return 0
            content = bsl_path.read_text(encoding="utf-8", errors="replace")
            rel = bsl_path.relative_to(self.source_root).as_posix()
            old_ids = self.bsl_store.list_routine_vector_ids(rel)
            if old_ids:
                self.vector_store.delete_bsl(old_ids)
            rows = routines_for_embedding(rel, rel, content)
            if not rows:
                return 0
            for batch_start in range(0, len(rows), _UPSERT_BATCH):
                batch = rows[batch_start : batch_start + _UPSERT_BATCH]
                self._upsert_bsl_routine_batch(batch)
            return len(rows)
        except Exception as exc:
            logger.warning("Vector index bsl %s: %s", bsl_path, exc)
            return 0

    def _upsert_metadata_batch(self, rows: list[dict]) -> None:
        ids = [r["full_name"] for r in rows]
        documents = [r["text"] for r in rows]
        metadatas = [
            {
                "full_name": r["full_name"],
                "object_type": r["object_type"],
                "mdo_path": r["mdo_path"],
            }
            for r in rows
        ]
        self.vector_store.upsert_metadata(ids=ids, documents=documents, metadatas=metadatas)

    def _upsert_bsl_routine_batch(self, rows: list[dict]) -> None:
        ids = [r["vector_id"] for r in rows]
        documents = [r["text"] for r in rows]
        metadatas = [
            {
                "vector_id": r["vector_id"],
                "module_path": r["module_path"],
                "rel_path": r["rel_path"],
                "routine_name": r["routine_name"],
                "kind": r["kind"],
                "line": r["line"],
            }
            for r in rows
        ]
        self.vector_store.upsert_bsl(ids=ids, documents=documents, metadatas=metadatas)
