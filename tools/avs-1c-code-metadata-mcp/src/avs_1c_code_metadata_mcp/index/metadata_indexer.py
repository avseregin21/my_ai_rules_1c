"""Full scan of SOURCE_ROOT for .mdo files and FTS index build."""

from __future__ import annotations

import logging
from pathlib import Path

from avs_1c_code_metadata_mcp.mdo.parser import parse_mdo_file
from avs_1c_code_metadata_mcp.index.graph_store import GraphStore
from avs_1c_code_metadata_mcp.index.store import MetadataStore

logger = logging.getLogger(__name__)

BATCH_SIZE = 200


class MetadataIndexer:
    def __init__(
        self,
        source_root: Path,
        store: MetadataStore,
        graph_store: GraphStore | None = None,
    ) -> None:
        self.source_root = source_root.resolve()
        self.store = store
        self.graph_store = graph_store

    def full_reindex(self) -> dict:
        if not self.source_root.is_dir():
            return {
                "status": "error",
                "message": f"SOURCE_ROOT not found: {self.source_root}",
                "indexed": 0,
                "errors": 0,
            }

        self.store.clear()
        if self.graph_store:
            self.graph_store.clear_type_refs()
        mdo_files = sorted(self.source_root.rglob("*.mdo"))
        indexed = 0
        errors = 0
        batch = 0

        for mdo_path in mdo_files:
            try:
                obj = parse_mdo_file(mdo_path, self.source_root)
                if obj is None:
                    errors += 1
                    continue
                self.store.upsert_object(obj)
                if self.graph_store:
                    self.graph_store.replace_refs_for_object(obj)
                indexed += 1
                batch += 1
                if batch >= BATCH_SIZE:
                    self.store.commit()
                    batch = 0
                    logger.info("Indexed %s metadata objects...", indexed)
            except OSError as exc:
                logger.warning("Skip %s: %s", mdo_path, exc)
                errors += 1

        self.store.commit()

        return {
            "status": "ok",
            "indexed": indexed,
            "errors": errors,
            "mdo_files": len(mdo_files),
        }

    def index_mdo_file(self, mdo_path: Path, *, replace_existing: bool = False) -> str:
        """Index one .mdo file. Returns ok | skip | error."""
        try:
            if replace_existing:
                mdo_abs = str(mdo_path.resolve())
                if self.graph_store:
                    full_name = self.store.get_full_name_by_mdo_path(mdo_abs)
                    if full_name:
                        self.graph_store.delete_type_refs_for_source(full_name)
                self.store.delete_by_mdo_path(mdo_abs)
            obj = parse_mdo_file(mdo_path, self.source_root)
            if obj is None:
                return "skip"
            self.store.upsert_object(obj)
            if self.graph_store:
                self.graph_store.replace_refs_for_object(obj)
            return "ok"
        except OSError as exc:
            logger.warning("Skip %s: %s", mdo_path, exc)
            return "error"

    def apply_incremental(
        self,
        deleted_rel: list[str],
        added_or_modified_rel: list[str],
    ) -> dict:
        deleted = 0
        for rel in deleted_rel:
            mdo_abs = str((self.source_root / rel).resolve())
            if self.graph_store:
                full_name = self.store.get_full_name_by_mdo_path(mdo_abs)
                if full_name:
                    self.graph_store.delete_type_refs_for_source(full_name)
            deleted += self.store.delete_by_mdo_path(mdo_abs)

        indexed = 0
        errors = 0
        skipped = 0
        seen: set[str] = set()
        for rel in added_or_modified_rel:
            if rel in seen:
                continue
            seen.add(rel)
            path = self.source_root / rel
            if not path.is_file():
                skipped += 1
                continue
            outcome = self.index_mdo_file(path, replace_existing=True)
            if outcome == "ok":
                indexed += 1
            elif outcome == "error":
                errors += 1
            else:
                skipped += 1

        self.store.commit()
        return {
            "deleted": deleted,
            "indexed": indexed,
            "errors": errors,
            "skipped": skipped,
        }
