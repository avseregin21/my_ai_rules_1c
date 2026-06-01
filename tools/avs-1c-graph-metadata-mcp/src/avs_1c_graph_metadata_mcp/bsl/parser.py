"""Lightweight BSL module parser (regex, v1)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_PROCEDURE_RE = re.compile(
    r"^[ \t]*(?:Процедура|Procedure)\s+([A-Za-zА-Яа-яЁё0-9_]+)\s*\(",
    re.MULTILINE | re.IGNORECASE,
)
_FUNCTION_RE = re.compile(
    r"^[ \t]*(?:Функция|Function)\s+([A-Za-zА-Яа-яЁё0-9_]+)\s*\(",
    re.MULTILINE | re.IGNORECASE,
)
_REGION_RE = re.compile(r"^[ \t]*#Область\s+(.+?)\s*$", re.MULTILINE)
_EXPORT_RE = re.compile(r"(?:Экспорт|Export)", re.IGNORECASE)


@dataclass
class RoutineInfo:
    name: str
    kind: str  # procedure | function
    line: int
    export: bool


@dataclass
class RegionInfo:
    name: str
    line: int


@dataclass
class ModuleStructure:
    procedures: list[RoutineInfo] = field(default_factory=list)
    functions: list[RoutineInfo] = field(default_factory=list)
    regions: list[RegionInfo] = field(default_factory=list)
    line_count: int = 0

    def to_dict(self) -> dict:
        return {
            "procedures": [_routine_dict(r) for r in self.procedures],
            "functions": [_routine_dict(r) for r in self.functions],
            "regions": [{"name": r.name, "line": r.line} for r in self.regions],
            "line_count": self.line_count,
            "procedure_count": len(self.procedures),
            "function_count": len(self.functions),
        }


def _routine_dict(routine: RoutineInfo) -> dict:
    return {
        "name": routine.name,
        "line": routine.line,
        "export": routine.export,
    }


def parse_module(content: str) -> ModuleStructure:
    lines = content.splitlines()
    structure = ModuleStructure(line_count=len(lines))

    for match in _REGION_RE.finditer(content):
        line = content[: match.start()].count("\n") + 1
        structure.regions.append(RegionInfo(name=match.group(1).strip(), line=line))

    for match in _PROCEDURE_RE.finditer(content):
        line = content[: match.start()].count("\n") + 1
        line_end = content.find("\n", match.start())
        line_text = content[match.start() : line_end if line_end >= 0 else len(content)]
        structure.procedures.append(
            RoutineInfo(
                name=match.group(1),
                kind="procedure",
                line=line,
                export=bool(_EXPORT_RE.search(line_text)),
            )
        )

    for match in _FUNCTION_RE.finditer(content):
        line = content[: match.start()].count("\n") + 1
        line_end = content.find("\n", match.start())
        line_text = content[match.start() : line_end if line_end >= 0 else len(content)]
        structure.functions.append(
            RoutineInfo(
                name=match.group(1),
                kind="function",
                line=line,
                export=bool(_EXPORT_RE.search(line_text)),
            )
        )

    return dedupe_module_structure(structure)[0]


def dedupe_module_structure(
    structure: ModuleStructure,
) -> tuple[ModuleStructure, int]:
    """
    Remove duplicate routine names within one module (first declaration wins by line).
    Regex parser can match the same name twice (comment/string line, duplicate header).
    """
    seen: set[str] = set()
    skipped = 0
    procedures: list[RoutineInfo] = []
    functions: list[RoutineInfo] = []

    for routine in sorted(
        structure.procedures + structure.functions,
        key=lambda item: item.line,
    ):
        if routine.name in seen:
            skipped += 1
            continue
        seen.add(routine.name)
        if routine.kind == "procedure":
            procedures.append(routine)
        else:
            functions.append(routine)

    deduped = ModuleStructure(
        procedures=procedures,
        functions=functions,
        regions=structure.regions,
        line_count=structure.line_count,
    )
    return deduped, skipped
