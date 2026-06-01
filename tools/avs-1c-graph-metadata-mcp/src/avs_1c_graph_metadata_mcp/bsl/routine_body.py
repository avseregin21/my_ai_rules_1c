"""Extract BSL routine signatures and bodies from module text."""

from __future__ import annotations

import re

_HEADER_RE = re.compile(
    r"^[ \t]*(?:Процедура|Procedure|Функция|Function)\s+([A-Za-zА-Яа-яЁё0-9_]+)\s*\(",
    re.MULTILINE | re.IGNORECASE,
)
_END_RE = re.compile(
    r"^[ \t]*(?:КонецПроцедуры|EndProcedure|КонецФункции|EndFunction)\s*",
    re.MULTILINE | re.IGNORECASE,
)


def extract_routine_body(content: str, routine_name: str, start_line: int) -> str:
    """Return full routine text from module content (L0), or empty if not found."""
    lines = content.splitlines()
    if start_line < 1 or start_line > len(lines):
        return ""

    start_idx = start_line - 1
    header_line = lines[start_idx]
    if routine_name not in header_line:
        for idx in range(max(0, start_idx - 2), min(len(lines), start_idx + 3)):
            if routine_name in lines[idx] and _HEADER_RE.search(lines[idx]):
                start_idx = idx
                header_line = lines[idx]
                break

    end_idx = start_idx + 1
    while end_idx < len(lines):
        if _END_RE.match(lines[end_idx]):
            end_idx += 1
            break
        if end_idx > start_idx and _HEADER_RE.match(lines[end_idx]):
            break
        end_idx += 1

    return "\n".join(lines[start_idx:end_idx])


def extract_signature(content: str, routine_name: str, start_line: int) -> str:
    """First line of routine declaration (L1)."""
    body = extract_routine_body(content, routine_name, start_line)
    if not body:
        return ""
    first = body.splitlines()[0].strip()
    return first
