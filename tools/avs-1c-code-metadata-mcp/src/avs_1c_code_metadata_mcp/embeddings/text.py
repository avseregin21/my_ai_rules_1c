"""Text payloads for embedding (metadata object / BSL routine)."""

from __future__ import annotations

EMBED_TEXT_MAX_CHARS = 12_000


def metadata_embed_text(
    *,
    full_name: str,
    name: str,
    synonym: str,
    comment: str,
    explanation: str,
) -> str:
    parts = [full_name, name, synonym, comment, explanation]
    text = "\n".join(p for p in parts if p and p.strip())
    return text[:EMBED_TEXT_MAX_CHARS]


def routine_vector_id(module_path: str, kind: str, routine_name: str) -> str:
    """Stable Chroma id: one procedure/function per vector."""
    return f"{module_path}#{kind}:{routine_name}"


def routine_embed_text(
    module_path: str,
    routine_name: str,
    kind: str,
    body: str,
) -> str:
    header = f"{module_path}\n{kind} {routine_name}"
    body_trimmed = body.strip()[:EMBED_TEXT_MAX_CHARS]
    return f"{header}\n{body_trimmed}" if body_trimmed else header
