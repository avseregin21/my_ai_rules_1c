"""Index .mdo and .bsl into GraphStore."""

from __future__ import annotations

import logging
import sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path

from avs_1c_graph_metadata_mcp.bsl.calls import extract_call_edges
from avs_1c_graph_metadata_mcp.bsl.parser import dedupe_module_structure, parse_module
from avs_1c_graph_metadata_mcp.index.graph_store import GraphStore, _EDGE_SUBSCRIBES
from avs_1c_graph_metadata_mcp.mdo.graph_extract import (
    extract_register_records,
    extract_uuid,
    list_forms_for_object,
    parse_event_subscription,
    register_record_to_qualified,
)
from avs_1c_graph_metadata_mcp.mdo.help_text import collect_help_text
from avs_1c_graph_metadata_mcp.mdo.parser import parse_mdo_file
from avs_1c_graph_metadata_mcp.mdo.types import MetadataObject

logger = logging.getLogger(__name__)

BATCH_SIZE = 200
_MAX_MODULE_BYTES = 5 * 1024 * 1024


class GraphIndexer:
    def __init__(self, source_root: Path, store: GraphStore) -> None:
        self.source_root = source_root.resolve()
        self.store = store

    def full_reindex(self) -> dict:
        if not self.source_root.is_dir():
            return {
                "status": "error",
                "message": f"SOURCE_ROOT not found: {self.source_root}",
            }

        self.store.clear()
        mdo_stats = self._index_all_mdo()
        bsl_stats = self._index_all_bsl()
        self.store.commit()

        return {
            "status": "ok",
            "metadata": mdo_stats,
            "bsl": bsl_stats,
            "graph_nodes": self.store.object_count() + self.store.routine_count(),
            "graph_edges": self.store.edge_count(),
        }

    def _index_all_mdo(self) -> dict:
        indexed = 0
        errors = 0
        for mdo_path in sorted(self.source_root.rglob("*.mdo")):
            if self.index_mdo_file(mdo_path) == "ok":
                indexed += 1
            else:
                errors += 1
            if indexed % BATCH_SIZE == 0 and indexed:
                self.store.commit()
                logger.info("Indexed %s .mdo objects...", indexed)
        self.store.commit()
        return {"indexed": indexed, "errors": errors}

    def _index_all_bsl(self) -> dict:
        modules = 0
        routines = 0
        calls = 0
        errors = 0
        for bsl_path in sorted(self.source_root.rglob("*.bsl")):
            stats = self.index_bsl_file(bsl_path)
            if stats.get("status") == "ok":
                modules += 1
                routines += stats.get("routines", 0)
                calls += stats.get("calls", 0)
            elif stats.get("status") == "error":
                errors += 1
            if modules % BATCH_SIZE == 0 and modules:
                self.store.commit()
                logger.info(
                    "Indexed %s BSL modules (%s routines, %s call edges)...",
                    modules,
                    routines,
                    calls,
                )
        self.store.commit()
        return {
            "modules": modules,
            "routines": routines,
            "calls": calls,
            "errors": errors,
        }

    def index_mdo_file(self, mdo_path: Path, *, replace: bool = False) -> str:
        try:
            obj = parse_mdo_file(mdo_path, self.source_root)
            if obj is None:
                return "skip"
            if replace:
                self.store.delete_object(obj.full_name)

            tree = ET.parse(mdo_path)
            root = tree.getroot()
            uuid = extract_uuid(root)

            help_text = collect_help_text(mdo_path)
            self.store.upsert_object(obj, uuid=uuid, help_text=help_text)
            self.store.replace_type_refs(obj)

            registers = extract_register_records(root)
            if registers and obj.object_type == "Документ":
                self.store.replace_movements_for_document(obj.full_name, registers)

            forms = list_forms_for_object(mdo_path)
            if forms:
                self.store.replace_contains_forms(obj.full_name, forms)

            sub = parse_event_subscription(mdo_path, self.source_root)
            if sub:
                self._index_event_subscription(sub)

            return "ok"
        except (OSError, ET.ParseError) as exc:
            logger.warning("Skip %s: %s", mdo_path, exc)
            return "error"

    def _index_event_subscription(self, sub: dict) -> None:
        full_name = sub["full_name"]
        stub = MetadataObject(
            name=sub["name"],
            full_name=full_name,
            object_type="ПодпискаНаСобытие",
            object_type_plural="ПодпискиНаСобытия",
            comment=sub.get("handler", ""),
            mdo_path=sub.get("mdo_path", ""),
            root_tag="EventSubscription",
        )
        self.store.upsert_object(stub)
        source_filter = sub.get("source", "")
        if source_filter:
            for part in source_filter.replace(",", " ").split():
                part = part.strip()
                qualified = register_record_to_qualified(part) or part
                if qualified:
                    self.store.add_edge(
                        _EDGE_SUBSCRIBES,
                        full_name,
                        qualified,
                        field_path="source",
                    )

    def index_bsl_file(self, bsl_path: Path) -> dict:
        try:
            rel = bsl_path.resolve().relative_to(self.source_root)
            module_path = rel.as_posix()
        except ValueError:
            module_path = str(bsl_path)

        try:
            size = bsl_path.stat().st_size
            if size > _MAX_MODULE_BYTES:
                return {"status": "skip", "reason": "too_large"}
            content = bsl_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return {"status": "error", "message": str(exc)}

        structure, dup_skipped = dedupe_module_structure(parse_module(content))
        if dup_skipped:
            logger.warning(
                "Skipped %s duplicate routine name(s) in module %s",
                dup_skipped,
                module_path,
            )
        call_edges = extract_call_edges(module_path, content, structure)
        owner = self._owner_for_module(bsl_path)
        try:
            routine_count, call_count = self.store.index_bsl_module(
                module_path,
                structure,
                call_edges,
                owner_object=owner,
                content=content,
            )
        except sqlite3.IntegrityError as exc:
            logger.error("BSL index failed for %s: %s", module_path, exc)
            return {"status": "error", "message": str(exc), "module_path": module_path}
        return {"status": "ok", "routines": routine_count, "calls": call_count}

    def _owner_for_module(self, bsl_path: Path) -> str | None:
        try:
            rel = bsl_path.resolve().relative_to(self.source_root)
        except ValueError:
            return None
        parts = rel.parts
        if len(parts) < 3:
            return None
        folder = parts[0]
        name = parts[1]
        mdo_path = self.source_root / folder / name / f"{name}.mdo"
        if not mdo_path.is_file():
            return None
        obj = parse_mdo_file(mdo_path, self.source_root)
        return obj.full_name if obj else None

    def apply_incremental_mdo(
        self,
        deleted_rel: list[str],
        added_or_modified_rel: list[str],
    ) -> dict:
        deleted = 0
        for rel in deleted_rel:
            mdo_abs = str((self.source_root / rel).resolve())
            full_name = self.store.get_full_name_by_mdo_path(mdo_abs)
            if full_name:
                self.store.delete_object(full_name)
                deleted += 1

        indexed = 0
        errors = 0
        seen: set[str] = set()
        for rel in added_or_modified_rel:
            if rel in seen:
                continue
            seen.add(rel)
            path = self.source_root / rel
            if not path.is_file():
                continue
            outcome = self.index_mdo_file(path, replace=True)
            if outcome == "ok":
                indexed += 1
            elif outcome == "error":
                errors += 1

        self.store.commit()
        return {"deleted": deleted, "indexed": indexed, "errors": errors}

    def apply_incremental_bsl(
        self,
        deleted_rel: list[str],
        added_or_modified_rel: list[str],
    ) -> dict:
        for rel in deleted_rel:
            self.store.delete_edges_for_module(rel.replace("\\", "/"))

        modules = 0
        for rel in added_or_modified_rel:
            path = self.source_root / rel
            if path.is_file():
                if self.index_bsl_file(path).get("status") == "ok":
                    modules += 1

        self.store.commit()
        return {"modules": modules}
