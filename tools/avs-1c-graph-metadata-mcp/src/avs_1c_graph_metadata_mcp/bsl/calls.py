"""Extract procedure/function call edges from BSL (regex, v1)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from avs_1c_graph_metadata_mcp.bsl.parser import ModuleStructure, RoutineInfo

_CALL_RE = re.compile(
    r"(?<![\wА-Яа-яЁё0-9_])"
    r"([A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё_]*(?:\.[A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё_]*)?)"
    r"\s*\(",
)

_EXCLUDE_NAMES = frozenset(
    {
        "Если",
        "Тогда",
        "Иначе",
        "ИначеЕсли",
        "КонецЕсли",
        "Для",
        "Каждого",
        "Из",
        "По",
        "Цикл",
        "КонецЦикла",
        "Пока",
        "Попытка",
        "Исключение",
        "КонецПопытки",
        "Возврат",
        "Продолжить",
        "Прервать",
        "Новый",
        "Тип",
        "ЗначениеЗаполнено",
        "СтрЗаменить",
        "СтрНайти",
        "Макс",
        "Мин",
        "Окр",
        "Цел",
        "Сообщить",
        "Процедура",
        "Функция",
        "КонецПроцедуры",
        "КонецФункции",
        "Procedure",
        "Function",
        "EndProcedure",
        "EndFunction",
        "If",
        "Then",
        "Else",
        "EndIf",
        "For",
        "Each",
        "In",
        "Do",
        "While",
        "Try",
        "Except",
        "EndTry",
        "Return",
        "Continue",
        "Break",
        "New",
    }
)


@dataclass(frozen=True)
class CallEdge:
    caller_module: str
    caller_routine: str
    callee_name: str
    callee_module: str | None
    callee_qualified: str
    line: int


def extract_call_edges(
    module_path: str,
    content: str,
    structure: ModuleStructure,
) -> list[CallEdge]:
    edges: list[CallEdge] = []
    seen: set[tuple[str, str, str, int]] = set()

    for routine, body, line_offset in _iter_routine_bodies(content, structure):
        for edge in _calls_in_body(module_path, routine.name, body, line_offset):
            key = (
                edge.caller_module,
                edge.caller_routine,
                edge.callee_qualified,
                edge.line,
            )
            if key in seen:
                continue
            seen.add(key)
            edges.append(edge)

    return edges


def _iter_routine_bodies(
    content: str,
    structure: ModuleStructure,
) -> list[tuple[RoutineInfo, str, int]]:
    lines = content.splitlines()
    routines = sorted(
        structure.procedures + structure.functions,
        key=lambda item: item.line,
    )
    result: list[tuple[RoutineInfo, str, int]] = []

    for index, routine in enumerate(routines):
        start = max(0, routine.line - 1)
        end = routines[index + 1].line - 1 if index + 1 < len(routines) else len(lines)
        body = "\n".join(lines[start:end])
        result.append((routine, body, routine.line))

    return result


def _calls_in_body(
    module_path: str,
    routine_name: str,
    body: str,
    line_offset: int,
) -> list[CallEdge]:
    edges: list[CallEdge] = []
    lines = body.splitlines()

    for line_index, line in enumerate(lines):
        for match in _CALL_RE.finditer(line):
            qualified = match.group(1)
            if not qualified or qualified in _EXCLUDE_NAMES:
                continue
            if qualified.startswith("#"):
                continue

            callee_module: str | None = None
            callee_name = qualified
            if "." in qualified:
                parts = qualified.split(".", 1)
                callee_module = parts[0]
                callee_name = parts[1]
                if callee_name in _EXCLUDE_NAMES:
                    continue

            edges.append(
                CallEdge(
                    caller_module=module_path,
                    caller_routine=routine_name,
                    callee_name=callee_name,
                    callee_module=callee_module,
                    callee_qualified=qualified,
                    line=line_offset + line_index,
                )
            )

    return edges
