"""MCP HTTP server — structural metadata graph (stage 1)."""

from __future__ import annotations

import json
import logging

from mcp.server.fastmcp import FastMCP

from avs_1c_graph_metadata_mcp.config import Settings, load_settings
from avs_1c_graph_metadata_mcp.index.bundle import GraphBundle
from avs_1c_graph_metadata_mcp.index.reindex_coordinator import ReindexCoordinator
from avs_1c_graph_metadata_mcp.manifest import Manifest
from avs_1c_graph_metadata_mcp.tools.dossier import get_object_dossier as run_get_object_dossier
from avs_1c_graph_metadata_mcp.tools.prompt import get_metadata_prompt as run_get_metadata_prompt
from avs_1c_graph_metadata_mcp.tools.search_metadata import search_metadata as run_search_metadata
from avs_1c_graph_metadata_mcp.tools.semantic_search import (
    business_search as run_business_search,
    compare_base_and_extension as run_compare_base_and_extension,
    execute_graph_query as run_execute_graph_query,
    search_code as run_search_code,
    search_metadata_by_description as run_search_metadata_by_description,
)

logger = logging.getLogger(__name__)

_bundle_cache: dict[str, GraphBundle] = {}


def _get_bundle(cfg: Settings) -> GraphBundle:
    key = str(cfg.graph_db_path)
    if key not in _bundle_cache:
        _bundle_cache[key] = GraphBundle(cfg.graph_db_path)
    return _bundle_cache[key]


def create_mcp(settings: Settings | None = None) -> FastMCP:
    cfg = settings or load_settings()
    cfg.index_path.mkdir(parents=True, exist_ok=True)
    cfg.graph_path.mkdir(parents=True, exist_ok=True)

    mcp = FastMCP(
        "avs-1c-graph-metadata-mcp",
        host=cfg.mcp_host,
        port=cfg.mcp_port,
    )

    @mcp.tool()
    def stats() -> str:
        """Graph index statistics: nodes, edges by type, manifest, parser limitations."""
        manifest = _load_manifest(cfg)
        store = _get_bundle(cfg).graph
        payload = {
            "project_id": cfg.project_id,
            "source_root": str(cfg.source_root),
            "source_root_exists": cfg.source_root.is_dir(),
            "index_path": str(cfg.index_path),
            "graph_db": str(cfg.graph_db_path),
            "git_repo_root": str(cfg.git_repo_root) if cfg.git_repo_root else None,
            "index_version": manifest.index_version,
            "embeddings": manifest.embeddings,
            "last_indexed_commit": manifest.last_indexed_commit,
            "last_incremental_at": manifest.last_incremental_at,
            "last_full_reindex_at": manifest.last_full_reindex_at,
            "stage": "2 — structural graph + FTS (SQLite, no Neo4j)",
            **store.stats_payload(),
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)

    @mcp.tool()
    def reindex(force: bool = False) -> str:
        """
        Rebuild graph index.
        force=false: incremental (git diff).
        force=true: full reindex of .mdo and .bsl under SOURCE_ROOT.
        """
        manifest = _load_manifest(cfg)
        bundle = _get_bundle(cfg)
        coordinator = ReindexCoordinator(cfg, bundle)
        result = coordinator.run_reindex(manifest, force=force)

        manifest.project_id = cfg.project_id
        manifest.source_root = str(cfg.source_root)
        manifest.graph_nodes = bundle.graph.object_count() + bundle.graph.routine_count()
        manifest.graph_edges = bundle.graph.edge_count()
        manifest.save(cfg.manifest_path)

        return json.dumps(
            {
                "status": result.get("status", "ok"),
                "force": force,
                "message": result.get("message", ""),
                "result": result,
                "graph_nodes": manifest.graph_nodes,
                "graph_edges": manifest.graph_edges,
                "last_indexed_commit": manifest.last_indexed_commit,
                "manifest_path": str(cfg.manifest_path),
            },
            ensure_ascii=False,
            indent=2,
        )

    @mcp.tool()
    def get_object_dossier(
        object_name: str,
        sections: list[str] | None = None,
        project_name: str | None = None,
    ) -> str:
        """Comprehensive structural passport for a metadata object."""
        _ = project_name
        return run_get_object_dossier(
            _get_bundle(cfg).graph,
            cfg.source_root,
            object_name,
            sections=sections,
        )

    @mcp.tool()
    def trace_impact(
        object_name: str,
        depth: int = 3,
        direction: str = "downstream",
        relationship_types: list[str] | None = None,
        project_name: str | None = None,
    ) -> str:
        """Recursive impact analysis across USED_IN, DO_MOVEMENTS_IN, CALLS."""
        _ = project_name
        result = _get_bundle(cfg).graph.trace_impact(
            object_name,
            depth=depth,
            direction=direction,
            relationship_types=relationship_types,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    @mcp.tool()
    def trace_call_chain(
        routine_name: str,
        object_name: str | None = None,
        direction: str = "callees",
        depth: int = 3,
        project_name: str | None = None,
    ) -> str:
        """Recursive BSL call graph traversal."""
        _ = project_name
        result = _get_bundle(cfg).graph.trace_call_chain(
            routine_name,
            object_name=object_name,
            direction=direction,
            depth=depth,
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

    @mcp.tool()
    def find_objects_using_object(
        object_name: str,
        project_name: str | None = None,
    ) -> str:
        """Metadata objects where object_name is used as a type reference."""
        _ = project_name
        result = _get_bundle(cfg).graph.find_objects_using_object(object_name)
        return json.dumps(result, ensure_ascii=False, indent=2)

    @mcp.tool()
    def find_usages_of_object(
        object_name: str,
        project_name: str | None = None,
    ) -> str:
        """Attributes/dimensions/resources referencing object_name."""
        _ = project_name
        result = _get_bundle(cfg).graph.find_usages_of_object(object_name)
        return json.dumps(result, ensure_ascii=False, indent=2)

    @mcp.tool()
    def find_register_movement_docs(
        register_name: str,
        project_name: str | None = None,
    ) -> str:
        """Documents that post movements into the given register."""
        _ = project_name
        result = _get_bundle(cfg).graph.find_register_movement_docs(register_name)
        return json.dumps(result, ensure_ascii=False, indent=2)

    @mcp.tool()
    def search_metadata(query: str, project_name: str | None = None) -> str:
        """Deterministic JSON-template metadata queries (no NL→Cypher)."""
        _ = project_name
        return run_search_metadata(_get_bundle(cfg).graph, query)

    @mcp.tool()
    def get_metadata_prompt() -> str:
        """SQLite graph schema and JSON template list (Cypher not supported)."""
        return run_get_metadata_prompt()

    @mcp.tool()
    def resolve_qualified_name(qualified_name: str) -> str:
        """Resolve dot-notation 1C qualified names against the graph index."""
        result = _get_bundle(cfg).graph.resolve_qualified_name(qualified_name)
        return json.dumps(result, ensure_ascii=False, indent=2)

    @mcp.tool()
    def find_by_guid(guid: str) -> str:
        """Find metadata object by UUID from .mdo."""
        result = _get_bundle(cfg).graph.find_by_guid(guid)
        return json.dumps(result, ensure_ascii=False, indent=2)

    @mcp.tool()
    def search_metadata_by_description(
        query: str,
        top_k: int = 10,
        filter_type: str | None = None,
        project_name: str | None = None,
        use_fuzzy: bool = False,
        alpha: float = 0.5,
    ) -> str:
        """FTS over name, synonym, comment, explanation, help (vectors: stage 3)."""
        _ = project_name
        return run_search_metadata_by_description(
            _get_bundle(cfg).graph,
            query,
            top_k=top_k,
            filter_type=filter_type,
            use_fuzzy=use_fuzzy,
            alpha=alpha,
        )

    @mcp.tool()
    def search_code(
        query: str,
        search_type: str = "hybrid",
        top_k: int = 3,
        filter_type: str | None = None,
        project_name: str | None = None,
        detail_level: str = "L1",
    ) -> str:
        """BSL code search (fulltext in stage 2; semantic/hybrid need stage 3)."""
        _ = project_name
        return run_search_code(
            _get_bundle(cfg).graph,
            query,
            search_type=search_type,
            top_k=top_k,
            filter_type=filter_type,
            detail_level=detail_level,
        )

    @mcp.tool()
    def business_search(
        query: str,
        top_k: int = 10,
        filter_type: str | None = None,
        include_structure: bool = True,
        project_name: str | None = None,
    ) -> str:
        """Business-description search with optional graph structure enrichment."""
        _ = project_name
        return run_business_search(
            _get_bundle(cfg).graph,
            cfg.source_root,
            query,
            top_k=top_k,
            filter_type=filter_type,
            include_structure=include_structure,
        )

    @mcp.tool()
    def compare_base_and_extension(
        object_name: str,
        extension_name: str,
    ) -> str:
        """Structural diff base vs extension object (when both are indexed)."""
        return run_compare_base_and_extension(
            _get_bundle(cfg).graph,
            object_name,
            extension_name,
        )

    @mcp.tool()
    def execute_graph_query(query: str) -> str:
        """Safe JSON graph queries (no arbitrary Cypher/SQL)."""
        return run_execute_graph_query(_get_bundle(cfg).graph, query)

    @mcp.tool(name="execute_metadata_cypher")
    def execute_metadata_cypher(query: str) -> str:
        """Alias for execute_graph_query — Cypher is not supported."""
        return run_execute_graph_query(_get_bundle(cfg).graph, query)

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
    coordinator = ReindexCoordinator(settings, bundle)
    result = coordinator.try_startup_incremental(manifest)
    if not result:
        return
    manifest.project_id = settings.project_id
    manifest.source_root = str(settings.source_root)
    manifest.graph_nodes = bundle.graph.object_count() + bundle.graph.routine_count()
    manifest.graph_edges = bundle.graph.edge_count()
    manifest.save(settings.manifest_path)
    logger.info("Startup reindex: %s", result.get("message", result.get("status")))


def run() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    settings.index_path.mkdir(parents=True, exist_ok=True)
    settings.graph_path.mkdir(parents=True, exist_ok=True)
    try:
        _startup_incremental(settings)
    except Exception as exc:
        logger.warning("Startup incremental reindex failed: %s", exc)
    mcp = create_mcp(settings)
    mcp.run(transport="streamable-http")
