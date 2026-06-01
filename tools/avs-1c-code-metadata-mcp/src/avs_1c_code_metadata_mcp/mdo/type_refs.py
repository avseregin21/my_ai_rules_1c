"""Extract metadata type reference edges from parsed .mdo objects (lite graph)."""

from __future__ import annotations

from dataclasses import dataclass

from avs_1c_code_metadata_mcp.mdo.types import MetadataField, MetadataObject, TabularSection

_PRIMITIVE_PREFIXES = (
    "String",
    "Number",
    "Boolean",
    "Date",
    "UUID",
    "Undefined",
    "TypeDescription",
    "BinaryData",
    "ValueStorage",
    "Any",
    "Null",
    "Std",
)

_REF_PREFIX_MAP: dict[str, str] = {
    "CatalogRef": "Справочник",
    "DocumentRef": "Документ",
    "EnumRef": "Перечисление",
    "ChartOfCharacteristicTypesRef": "ПланВидовХарактеристик",
    "ChartOfAccountsRef": "ПланСчетов",
    "ChartOfCalculationTypesRef": "ПланВидовРасчета",
    "ExchangePlanRef": "ПланОбмена",
    "BusinessProcessRef": "БизнесПроцесс",
    "TaskRef": "Задача",
    "DefinedTypeRef": "ОпределяемыйТип",
}


@dataclass(frozen=True)
class TypeRefEdge:
    source_object: str
    target_object: str
    field_path: str
    field_kind: str


def extract_type_refs(obj: MetadataObject) -> list[TypeRefEdge]:
    edges: list[TypeRefEdge] = []
    seen: set[tuple[str, str, str]] = set()

    for field in obj.attributes:
        _collect_field_edges(obj.full_name, f"attributes.{field.name}", "attribute", field, edges, seen)

    for field in obj.dimensions:
        _collect_field_edges(obj.full_name, f"dimensions.{field.name}", "dimension", field, edges, seen)

    for field in obj.resources:
        _collect_field_edges(obj.full_name, f"resources.{field.name}", "resource", field, edges, seen)

    for section in obj.tabular_sections:
        for attr in section.attributes:
            path = f"tabular_sections.{section.name}.{attr.name}"
            _collect_field_edges(obj.full_name, path, "tabular_attribute", attr, edges, seen)

    return edges


def metadata_type_to_qualified(type_text: str) -> str | None:
    text = (type_text or "").strip()
    if not text or any(text.startswith(prefix) for prefix in _PRIMITIVE_PREFIXES):
        return None

    if text.startswith("cfg:"):
        text = text[4:]

    if "." in text:
        prefix, name = text.split(".", 1)
        mapped = _REF_PREFIX_MAP.get(prefix)
        if mapped and name:
            return f"{mapped}.{name}"
        if _looks_like_qualified_metadata(prefix, name):
            return f"{prefix}.{name}"

    mapped = _REF_PREFIX_MAP.get(text)
    if mapped:
        return mapped

    return None


def _looks_like_qualified_metadata(prefix: str, name: str) -> bool:
    if not prefix or not name:
        return False
    if prefix.endswith("Ref"):
        return True
    known = {
        "Справочник",
        "Документ",
        "Перечисление",
        "РегистрНакопления",
        "РегистрСведений",
        "ОбщийМодуль",
        "ПланВидовХарактеристик",
    }
    return prefix in known


def _collect_field_edges(
    source_object: str,
    field_path: str,
    field_kind: str,
    field: MetadataField,
    edges: list[TypeRefEdge],
    seen: set[tuple[str, str, str]],
) -> None:
    for type_text in field.types:
        target = metadata_type_to_qualified(type_text)
        if not target:
            continue
        key = (source_object, target, field_path)
        if key in seen:
            continue
        seen.add(key)
        edges.append(
            TypeRefEdge(
                source_object=source_object,
                target_object=target,
                field_path=field_path,
                field_kind=field_kind,
            )
        )
