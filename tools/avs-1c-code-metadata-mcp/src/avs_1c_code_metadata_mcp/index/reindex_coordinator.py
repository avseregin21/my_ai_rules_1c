"""Full and incremental reindex orchestration (TZ §6, v2 vectors)."""

from __future__ import annotations

import logging

from avs_1c_code_metadata_mcp.config import Settings
from avs_1c_code_metadata_mcp.index.bundle import IndexBundle
from avs_1c_code_metadata_mcp.index.bsl_indexer import BslIndexer
from avs_1c_code_metadata_mcp.index.full_indexer import FullIndexer
from avs_1c_code_metadata_mcp.index.git_tracker import GitTracker
from avs_1c_code_metadata_mcp.index.metadata_indexer import MetadataIndexer
from avs_1c_code_metadata_mcp.index.vector_indexer import VectorIndexer
from avs_1c_code_metadata_mcp.index.vector_store import VectorStore
from avs_1c_code_metadata_mcp.manifest import INDEX_VERSION, Manifest, utc_now_iso

logger = logging.getLogger(__name__)


class ReindexCoordinator:
    def __init__(
        self,
        settings: Settings,
        bundle: IndexBundle,
        vector_store: VectorStore | None = None,
    ) -> None:
        self.settings = settings
        self.source_root = settings.source_root
        self.bundle = bundle
        self.metadata_store = bundle.metadata
        self.bsl_store = bundle.bsl
        self.graph_store = bundle.graph
        self.git = GitTracker(self.source_root, settings.git_repo_root)
        self.vector_store = vector_store
        self.vector_indexer = (
            VectorIndexer(
                self.source_root,
                self.metadata_store,
                self.bsl_store,
                vector_store,
            )
            if vector_store is not None
            else None
        )

    def should_full_reindex(self, manifest: Manifest) -> tuple[bool, str]:
        if manifest.index_version < INDEX_VERSION:
            return True, "manifest index_version older than current"

        if self.metadata_store.object_count() == 0:
            return True, "index is empty"

        if not manifest.last_full_reindex_at:
            return True, "no last_full_reindex_at in manifest"

        return False, ""

    def _apply_manifest_vectors(self, manifest: Manifest) -> None:
        if self.vector_store is None or not self.vector_store.enabled:
            manifest.embeddings = "disabled"
            manifest.embedding_model = None
            return
        count = self.vector_store.vector_count()
        if count > 0:
            manifest.embeddings = "enabled"
            manifest.embedding_model = self.vector_store.embedding_model
        else:
            manifest.embeddings = "disabled"
            manifest.embedding_model = None

    def _run_vector_full(self) -> dict:
        if self.vector_indexer is None:
            return {"status": "skipped", "reason": "no vector store"}
        logger.info("Vector phase: full reindex")
        return self.vector_indexer.full_reindex()

    def full_reindex(self, manifest: Manifest) -> dict:
        indexer = FullIndexer(self.source_root, self.bundle)
        result = indexer.full_reindex()
        vectors = self._run_vector_full()
        result["vectors"] = vectors
        now = utc_now_iso()
        head = self.git.head_commit() if self.git.available else None
        indexed_commit = self.settings.reindex_snapshot_commit or head
        manifest.last_full_reindex_at = now
        manifest.last_incremental_at = now
        if indexed_commit:
            manifest.last_indexed_commit = indexed_commit
        manifest.index_version = INDEX_VERSION
        self._apply_manifest_vectors(manifest)
        return {
            "mode": "full",
            "status": result.get("status", "ok"),
            "reason": "force=true or initial full",
            "git_head": head,
            "indexed_commit": indexed_commit,
            "metadata": result.get("metadata", {}),
            "bsl": result.get("bsl", {}),
            "vectors": vectors,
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
                "message": (
                    f"git diff {from_commit}..HEAD failed; "
                    "run reindex(force=true)."
                ),
            }

        mdo_changed = changes.mdo_added + changes.mdo_modified
        bsl_changed = changes.bsl_added + changes.bsl_modified

        vector_deletes: dict = {"status": "skipped"}
        vector_upserts: dict = {"status": "skipped"}
        if self.vector_indexer is not None:
            vector_deletes = self.vector_indexer.incremental_delete_vectors(
                mdo_deleted_rel=changes.mdo_deleted,
                bsl_deleted_rel=changes.bsl_deleted,
            )
            vector_upserts = self.vector_indexer.apply_incremental_upserts(
                mdo_changed_rel=mdo_changed,
                bsl_changed_rel=bsl_changed,
            )

        meta_indexer = MetadataIndexer(
            self.source_root,
            self.metadata_store,
            self.graph_store,
        )
        bsl_indexer = BslIndexer(self.source_root, self.bsl_store)

        meta_stats = meta_indexer.apply_incremental(
            changes.mdo_deleted,
            mdo_changed,
        )
        bsl_stats = bsl_indexer.apply_incremental(
            changes.bsl_deleted,
            bsl_changed,
        )

        vectors = {
            "deletes": vector_deletes,
            "upserts": vector_upserts,
        }

        manifest.last_indexed_commit = head
        manifest.last_incremental_at = utc_now_iso()
        self._apply_manifest_vectors(manifest)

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
            "vectors": vectors,
            "changes": {
                "mdo_added": len(changes.mdo_added),
                "mdo_modified": len(changes.mdo_modified),
                "mdo_deleted": len(changes.mdo_deleted),
                "bsl_added": len(changes.bsl_added),
                "bsl_modified": len(changes.bsl_modified),
                "bsl_deleted": len(changes.bsl_deleted),
            },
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
        """On container start: incremental only if index exists and not stale."""
        if self.metadata_store.object_count() == 0:
            logger.info("Startup: empty index, skip incremental (run reindex force=true)")
            return None

        need_full, reason = self.should_full_reindex(manifest)
        if need_full:
            logger.info("Startup: full reindex required (%s), not running automatically", reason)
            return None

        if not self.git.available or not manifest.last_indexed_commit:
            logger.info("Startup: git or last_indexed_commit missing, skip incremental")
            return None

        logger.info("Startup: running incremental reindex")
        return self.incremental_reindex(manifest)
