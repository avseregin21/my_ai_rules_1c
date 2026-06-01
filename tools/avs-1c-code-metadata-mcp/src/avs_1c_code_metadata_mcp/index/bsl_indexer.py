"""Full scan of SOURCE_ROOT for .bsl modules."""

from __future__ import annotations

import logging
from pathlib import Path

from avs_1c_code_metadata_mcp.bsl.parser import parse_module
from avs_1c_code_metadata_mcp.index.bsl_store import BslStore, MAX_MODULE_BYTES

logger = logging.getLogger(__name__)

BATCH_SIZE = 100


class BslIndexer:
    def __init__(self, source_root: Path, store: BslStore) -> None:
        self.source_root = source_root.resolve()
        self.store = store

    def full_reindex(self) -> dict:
        if not self.source_root.is_dir():
            return {
                "status": "error",
                "message": f"SOURCE_ROOT not found: {self.source_root}",
                "indexed": 0,
                "routines": 0,
                "errors": 0,
                "skipped_large": 0,
            }

        self.store.clear()
        bsl_files = sorted(self.source_root.rglob("*.bsl"))
        indexed = 0
        routines = 0
        errors = 0
        skipped_large = 0
        batch = 0

        for bsl_path in bsl_files:
            try:
                size = bsl_path.stat().st_size
                if size > MAX_MODULE_BYTES:
                    skipped_large += 1
                    continue

                content = bsl_path.read_text(encoding="utf-8", errors="replace")
                rel = bsl_path.relative_to(self.source_root).as_posix()
                module_path = rel
                structure = parse_module(content)
                self.store.upsert_module(module_path, rel, content, structure)
                indexed += 1
                routines += len(structure.procedures) + len(structure.functions)
                batch += 1
                if batch >= BATCH_SIZE:
                    self.store.commit()
                    batch = 0
                    logger.info("Indexed %s BSL modules...", indexed)
            except OSError as exc:
                logger.warning("Skip %s: %s", bsl_path, exc)
                errors += 1

        self.store.commit()

        return {
            "status": "ok",
            "indexed": indexed,
            "routines": routines,
            "errors": errors,
            "skipped_large": skipped_large,
            "bsl_files": len(bsl_files),
        }

    def index_bsl_file(self, bsl_path: Path) -> str:
        """Index one .bsl module. Returns ok | skip_large | skip | error."""
        try:
            size = bsl_path.stat().st_size
            if size > MAX_MODULE_BYTES:
                return "skip_large"
            content = bsl_path.read_text(encoding="utf-8", errors="replace")
            rel = bsl_path.relative_to(self.source_root).as_posix()
            structure = parse_module(content)
            self.store.upsert_module(rel, rel, content, structure)
            return "ok"
        except OSError as exc:
            logger.warning("Skip %s: %s", bsl_path, exc)
            return "error"

    def apply_incremental(
        self,
        deleted_rel: list[str],
        added_or_modified_rel: list[str],
    ) -> dict:
        deleted = 0
        for rel in deleted_rel:
            deleted += self.store.delete_module(rel)

        indexed = 0
        errors = 0
        skipped = 0
        skipped_large = 0
        seen: set[str] = set()
        for rel in added_or_modified_rel:
            if rel in seen:
                continue
            seen.add(rel)
            path = self.source_root / rel
            if not path.is_file():
                skipped += 1
                continue
            outcome = self.index_bsl_file(path)
            if outcome == "ok":
                indexed += 1
            elif outcome == "skip_large":
                skipped_large += 1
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
            "skipped_large": skipped_large,
        }
