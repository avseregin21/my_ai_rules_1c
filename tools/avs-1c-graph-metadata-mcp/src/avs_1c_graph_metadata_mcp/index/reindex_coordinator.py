"""Full and incremental reindex orchestration (TZ §6)."""

from __future__ import annotations

import logging

from avs_1c_graph_metadata_mcp.config import Settings
from avs_1c_graph_metadata_mcp.index.bundle import GraphBundle
from avs_1c_graph_metadata_mcp.index.git_tracker import GitTracker
from avs_1c_graph_metadata_mcp.index.graph_indexer import GraphIndexer
from avs_1c_graph_metadata_mcp.index.graph_store import GraphStore
from avs_1c_graph_metadata_mcp.manifest import INDEX_VERSION, Manifest, utc_now_iso

logger = logging.getLogger(__name__)


class ReindexCoordinator:
    def __init__(self, settings: Settings, bundle: GraphBundle) -> None:
        self.settings = settings
        self.source_root = settings.source_root
        self.bundle = bundle
        self.store = bundle.graph
        self.git = GitTracker(self.source_root, settings.git_repo_root)

    def should_full_reindex(self, manifest: Manifest) -> tuple[bool, str]:
        if manifest.index_version < INDEX_VERSION:
            return True, "manifest index_version older than current"
        if self.store.object_count() == 0:
            return True, "index is empty"
        if not manifest.last_full_reindex_at:
            return True, "no last_full_reindex_at in manifest"
        return False, ""

    def full_reindex(self, manifest: Manifest) -> dict:
        indexer = GraphIndexer(self.source_root, self.store)
        result = indexer.full_reindex()
        now = utc_now_iso()
        head = self.git.head_commit() if self.git.available else None
        indexed_commit = self.settings.reindex_snapshot_commit or head
        manifest.last_full_reindex_at = now
        manifest.last_incremental_at = now
        if indexed_commit:
            manifest.last_indexed_commit = indexed_commit
        manifest.index_version = INDEX_VERSION
        manifest.graph_nodes = self.store.object_count() + self.store.routine_count()
        manifest.graph_edges = self.store.edge_count()
        return {
            "mode": "full",
            "status": result.get("status", "ok"),
            "git_head": head,
            "indexed_commit": indexed_commit,
            **result,
        }

    def incremental_reindex(self, manifest: Manifest) -> dict:
        if not self.git.available:
            return {
                "mode": "incremental",
                "status": "error",
                "message": (
                    "Git repository not available. Mount GIT_REPO_ROOT with .git "
                    "or run reindex(force=true)."
                ),
            }

        if not manifest.last_indexed_commit:
            return {
                "mode": "incremental",
                "status": "need_full",
                "message": "No last_indexed_commit; run reindex(force=true) first.",
            }

        head = self.git.head_commit()
        if not head:
            return {
                "mode": "incremental",
                "status": "error",
                "message": "Cannot resolve HEAD commit.",
            }

        from_commit = manifest.last_indexed_commit
        if not self.git.is_ancestor(from_commit, head):
            return {
                "mode": "incremental",
                "status": "need_full",
                "message": (
                    "last_indexed_commit is not an ancestor of HEAD. "
                    "Run reindex(force=true) (or full on snapshot + catch-up)."
                ),
                "from_commit": from_commit,
                "to_commit": head,
            }

        if head == from_commit:
            return {
                "mode": "incremental",
                "status": "ok",
                "message": "Already up to date.",
                "from_commit": from_commit,
                "to_commit": head,
                "files_changed": 0,
            }

        changes = self.git.diff_since(from_commit)
        if changes is None:
            return {
                "mode": "incremental",
                "status": "need_full",
                "message": f"git diff {from_commit}..HEAD failed; run reindex(force=true).",
            }

        indexer = GraphIndexer(self.source_root, self.store)
        meta_stats = indexer.apply_incremental_mdo(
            changes.mdo_deleted,
            changes.mdo_added + changes.mdo_modified,
        )
        bsl_stats = indexer.apply_incremental_bsl(
            changes.bsl_deleted,
            changes.bsl_added + changes.bsl_modified,
        )

        manifest.last_indexed_commit = head
        manifest.last_incremental_at = utc_now_iso()
        manifest.graph_nodes = self.store.object_count() + self.store.routine_count()
        manifest.graph_edges = self.store.edge_count()

        return {
            "mode": "incremental",
            "status": "ok",
            "message": (
                f"Incremental reindex: {changes.total_files} file(s) "
                f"({from_commit[:8]}..{head[:8]})."
            ),
            "from_commit": from_commit,
            "to_commit": head,
            "files_changed": changes.total_files,
            "metadata": meta_stats,
            "bsl": bsl_stats,
        }

    def run_reindex(self, manifest: Manifest, *, force: bool) -> dict:
        if force:
            return self.full_reindex(manifest)

        need_full, reason = self.should_full_reindex(manifest)
        if need_full:
            logger.info("Auto full reindex: %s", reason)
            result = self.full_reindex(manifest)
            result["auto_full"] = True
            result["auto_full_reason"] = reason
            return result

        return self.incremental_reindex(manifest)

    def try_startup_incremental(self, manifest: Manifest) -> dict | None:
        if self.store.object_count() == 0:
            logger.info("Startup: empty graph index, skip incremental")
            return None

        need_full, reason = self.should_full_reindex(manifest)
        if need_full:
            logger.info("Startup: full reindex required (%s), not auto-running", reason)
            return None

        if not self.git.available or not manifest.last_indexed_commit:
            logger.info("Startup: git or last_indexed_commit missing, skip incremental")
            return None

        logger.info("Startup: running incremental reindex")
        return self.incremental_reindex(manifest)
