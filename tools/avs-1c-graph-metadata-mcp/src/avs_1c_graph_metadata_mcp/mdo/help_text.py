"""Extract help text fragments from EDT Help/ folders near metadata objects."""

from __future__ import annotations

import re
from pathlib import Path

_MAX_HELP_CHARS = 8000
_TAG_RE = re.compile(r"<[^>]+>")


def collect_help_text(mdo_path: Path) -> str:
    """
    Concatenate plain text from Help/*.html|htm under the object's directory.
    Returns empty string if no help files found.
    """
    obj_dir = mdo_path.parent
    help_dir = obj_dir / "Help"
    if not help_dir.is_dir():
        return ""

    parts: list[str] = []
    total = 0
    for path in sorted(help_dir.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in {".html", ".htm", ".md", ".txt"}:
            continue
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        plain = _TAG_RE.sub(" ", raw)
        plain = re.sub(r"\s+", " ", plain).strip()
        if not plain:
            continue
        parts.append(plain)
        total += len(plain)
        if total >= _MAX_HELP_CHARS:
            break

    text = " ".join(parts)
    return text[:_MAX_HELP_CHARS]
