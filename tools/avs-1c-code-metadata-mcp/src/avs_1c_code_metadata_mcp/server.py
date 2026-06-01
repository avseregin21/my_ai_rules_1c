"""MCP server — metadata + BSL + call graph + hybrid embeddings (v2)."""

from __future__ import annotations

import json
import logging

from mcp.server.fastmcp import FastMCP

from avs_1c_code_metadata_mcp.config import Settings, load_settings
from avs_1c_code_metadata_mcp.embeddings import create_embedding_client, load_embedding_settings
from avs_1c_code_metadata_mcp.index.bundle import IndexBundle
from avs_1c_code_metadata_mcp.index.reindex_coordinator import ReindexCoordinator
from avs_1c_code_metadata_mcp.index.vector_store import VectorStore
from avs_1c_code_metadata_mcp.manifest import Manifest
from avs_1c_code_metadata_mcp.tools.code import (
    codesearch as run_codesearch,
    get_module_structure as run_get_module_structure,
    search_function as run_search_function,
)
from avs_1c_code_metadata_mcp.tools.graph import (
    get_method_call_hierarchy as run_get_method_call_hierarchy,
    graph_dependencies as run_graph_dependencies,
)
from avs_1c_code_metadata_mcp.tools.metadata import (
    get_metadata_details as run_get_metadata_details,
    metadatasearch as run_metadatasearch,
)

logger = logging.getLogger(__name__)

_bundle_cache: dict[str, IndexBundle] = {}
_vector_cache: dict[str, VectorStore] = {}


def _get_bundle(cfg: Settings) -> IndexBundle:
    key = str(cfg.metadata_db_path)
    if key not in _bundle_cache:
        _bundle_cache[key] = IndexBundle(cfg.metadata_db_path)
    return _bundle_cache[key]


def _get_vector_store(cfg: Settings) -> VectorStore:
    key = str(cfg.vectors_path)
    if key not in _vector_cache:
        emb = load_embedding_settings()
        client = create_embedding_client(emb)
        _vector_cache[key] = VectorStore(cfg.vectors_path, client)
    return _vector_cache[key]


def create_mcp(settings: Settings | None = None) -> FastMCP:
    cfg = settings or load_settings()
    cfg.index_path.mkdir(parents=True, exist_ok=True)
    cfg.fts_path.mkdir(parents=True, exist_ok=True)
    cfg.vectors_path.mkdir(parents=True, exist_ok=True)

    mcp = FastMCP(
        "avs-1c-code-metadata-mcp",
        host=cfg.mcp_host,
        port=cfg.mcp_port,
    )

    @mcp.tool()
    def stats() -> str:
        """Index statistics: metadata, BSL, call graph, embeddings, manifest."""
        manifest = _load_manifest(cfg)
        bundle = _get_bundle(cfg)
        vectors = _get_vector_store(cfg)
        payload = {
            "project_id": cfg.project_id,
            "source_root": str(cfg.source_root),
            "source_root_exists": cfg.source_root.is_dir(),
            "index_path": str(cfg.index_path),
            "index_db": str(cfg.metadata_db_path),
            "metadata_objects": bundle.metadata.object_count(),
            "bsl_modules": bundle.bsl.module_count(),
            "bsl_routines": bundle.bsl.routine_count(),
            "call_edges": bundle.bsl.call_edge_count(),
            "type_refs": bundle.graph.type_ref_count(),
            "git_repo_root": str(cfg.git_repo_root) if cfg.git_repo_root else None,
            "index_version": manifest.index_version,
            "embeddings": manifest.embeddings,
            "embedding_model": manifest.embedding_model or vectors.embedding_model,
            "vector_count": vectors.vector_count(),
            "vector_metadata_count": vectors.metadata_count(),
            "vector_bsl_count": vectors.bsl_count(),
            "embeddings_api_configured": load_embedding_settings().enabled,
            "last_indexed_commit": manifest.last_indexed_commit,
            "last_incremental_at": manifest.last_incremental_at,
            "last_full_reindex_at": manifest.last_full_reindex_at,
            "stage": "v2 — FTS + optional Chroma hybrid search",
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)

    @mcp.tool()
    def reindex(force: bool = False) -> str:
        """
        Rebuild search index.
        force=false: incremental (git diff) for FTS and vectors.
        force=true: full reindex of .mdo, .bsl, and vector index.
        """
        manifest = _load_manifest(cfg)
        bundle = _get_bundle(cfg)
        vectors = _get_vector_store(cfg)
        coordinator = ReindexCoordinator(cfg, bundle, vectors)
        result = coordinator.run_reindex(manifest, force=force)

        manifest.project_id = cfg.project_id
        manifest.source_root = str(cfg.source_root)
        manifest.save(cfg.manifest_path)

        status = result.get("status", "ok")
        message = result.get("message", "")
        if force or result.get("mode") == "full":
            m = result.get("metadata", {})
            b = result.get("bsl", {})
            v = result.get("vectors", {})
            if not message:
                message = (
                    f"Full reindex: {m.get('indexed', 0)} metadata, "
                    f"{b.get('indexed', 0)} BSL modules, {b.get('routines', 0)} routines, "
                    f"{result.get('call_edges', bundle.bsl.call_edge_count())} call edges, "
                    f"{result.get('type_refs', bundle.graph.type_ref_count())} type refs, "
                    f"{v.get('vector_count', vectors.vector_count())} vectors."
                )

        return json.dumps(
            {
                "status": status,
                "force": force,
                "message": message,
                "result": result,
                "index_version": manifest.index_version,
                "embeddings": manifest.embeddings,
                "embedding_model": manifest.embedding_model,
                "vector_count": vectors.vector_count(),
                "last_indexed_commit": manifest.last_indexed_commit,
                "metadata_objects": bundle.metadata.object_count(),
                "bsl_modules": bundle.bsl.module_count(),
                "bsl_routines": bundle.bsl.routine_count(),
                "call_edges": bundle.bsl.call_edge_count(),
                "type_refs": bundle.graph.type_ref_count(),
                "manifest_path": str(cfg.manifest_path),
            },
            ensure_ascii=False,
            indent=2,
        )

    @mcp.tool()
    def metadatasearch(
        query: str,
        limit: int = 5,
        object_type: str = "",
        names_only: bool = False,
        grep: bool = False,
        search_type: str = "fts_only",
        alpha: float = 0.5,
    ) -> str:
        """Search metadata objects (FTS; optional hybrid/semantic with embeddings)."""
        return run_metadatasearch(
            _get_bundle(cfg).metadata,
            query=query,
            limit=limit,
            object_type=object_type,
            names_only=names_only,
            grep=grep,
            vector_store=_get_vector_store(cfg),
            search_type=search_type,
            alpha=alpha,
        )

    @mcp.tool()
    def get_metadata_details(object_name: str) -> str:
        """Full metadata structure for object_name (e.g. Документ.РеализацияТоваровУслуг)."""
        return run_get_metadata_details(
            _get_bundle(cfg).metadata,
            cfg.source_root,
            object_name,
        )

    @mcp.tool()
    def codesearch(
        query: str,
        limit: int = 5,
        grep: bool = False,
        search_type: str = "fts_only",
        alpha: float = 0.5,
    ) -> str:
        """Search BSL modules (FTS; optional hybrid/semantic with embeddings). Snippets max 4000 chars."""
        return run_codesearch(
            _get_bundle(cfg).bsl,
            query=query,
            limit=limit,
            grep=grep,
            vector_store=_get_vector_store(cfg),
            search_type=search_type,
            alpha=alpha,
        )

    @mcp.tool()
    def search_function(
        name: str,
        exact: bool = True,
        limit: int = 10,
        grep: bool = False,
    ) -> str:
        """Find procedures/functions by name with module path."""
        return run_search_function(
            _get_bundle(cfg).bsl,
            name=name,
            exact=exact,
            limit=limit,
            grep=grep,
        )

    @mcp.tool()
    def get_module_structure(module_path: str) -> str:
        """List procedures, functions, and #Область regions in a BSL module."""
        return run_get_module_structure(_get_bundle(cfg).bsl, module_path)

    @mcp.tool()
    def get_method_call_hierarchy(
        method_name: str,
        direction: str = "both",
        depth: int = 3,
    ) -> str:
        """Call graph for a procedure/function: callers, callees, or both (regex index, v1)."""
        return run_get_method_call_hierarchy(
            _get_bundle(cfg).bsl,
            method_name=method_name,
            direction=direction,
            depth=depth,
        )

    @mcp.tool()
    def graph_dependencies(
        object_name: str,
        direction: str = "forward",
        limit: int = 50,
    ) -> str:
        """Metadata type references from .mdo: forward or reverse (lite, no Neo4j)."""
        return run_graph_dependencies(
            _get_bundle(cfg).graph,
            object_name=object_name,
            direction=direction,
            limit=limit,
        )

    return mcp


def _load_manifest(cfg: Settings) -> Manifest:
    if cfg.manifest_path.is_file():
        manifest = Manifest.load(cfg.manifest_path)
        if not manifest.project_id:
            manifest.project_id = cfg.project_id
        if not manifest.source_root:
            manifest.source_root = str(cfg.source_root)
        return manifest
    manifest = Manifest.default(cfg.project_id, str(cfg.source_root))
    manifest.save(cfg.manifest_path)
    return manifest


def _startup_incremental(settings: Settings) -> None:
    manifest = _load_manifest(settings)
    bundle = _get_bundle(settings)
    vectors = _get_vector_store(settings)
    coordinator = ReindexCoordinator(settings, bundle, vectors)
    result = coordinator.try_startup_incremental(manifest)
    if not result:
        return
    manifest.project_id = settings.project_id
    manifest.source_root = str(settings.source_root)
    manifest.save(settings.manifest_path)
    logger.info("Startup reindex: %s", result.get("message", result.get("status")))


def run() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    settings.index_path.mkdir(parents=True, exist_ok=True)
    try:
        _startup_incremental(settings)
    except Exception as exc:
        logger.warning("Startup incremental reindex failed: %s", exc)
    mcp = create_mcp(settings)
    mcp.run(transport="streamable-http")
