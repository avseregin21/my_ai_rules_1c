"""FTS5 query building (shared by metadata and BSL search)."""

from __future__ import annotations

import re


def build_fts_query(query: str, *, use_fuzzy: bool = False) -> str:
    """
    Build FTS5 query: token prefix match, AND between tokens.
    Qualified names like РегистрНакопления.ТоварыОрганизаций stay as one token.
  use_fuzzy: OR between tokens instead of AND (broader recall).
    """
    text = query.strip()
    if not text:
        return ""

    tokens: list[str] = []
    for part in re.split(r"\s+", text):
        part = part.strip()
        if not part:
            continue
        if "." in part:
            escaped = part.replace('"', '""')
            tokens.append(f'"{escaped}"*')
        else:
            cleaned = re.sub(r'["*]', "", part)
            if cleaned:
                tokens.append(f"{cleaned}*")

    if not tokens:
        return ""
    joiner = " OR " if use_fuzzy else " "
    return joiner.join(tokens)
