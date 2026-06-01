"""Build per-routine embedding records from a BSL module."""

from __future__ import annotations

from avs_1c_code_metadata_mcp.bsl.parser import ModuleStructure, RoutineInfo, parse_module
from avs_1c_code_metadata_mcp.bsl.routine_body import extract_routine_body
from avs_1c_code_metadata_mcp.embeddings.text import routine_embed_text, routine_vector_id


def routines_for_embedding(
    module_path: str,
    rel_path: str,
    content: str,
) -> list[dict]:
    structure = parse_module(content)
    rows: list[dict] = []
    for routine in _all_routines(structure):
        body = extract_routine_body(content, routine.name, routine.line)
        if not body.strip():
            continue
        rows.append(
            {
                "vector_id": routine_vector_id(module_path, routine.kind, routine.name),
                "module_path": module_path,
                "rel_path": rel_path,
                "routine_name": routine.name,
                "kind": routine.kind,
                "line": routine.line,
                "export": routine.export,
                "text": routine_embed_text(
                    module_path,
                    routine.name,
                    routine.kind,
                    body,
                ),
            }
        )
    return rows


def _all_routines(structure: ModuleStructure) -> list[RoutineInfo]:
    return list(structure.procedures) + list(structure.functions)
