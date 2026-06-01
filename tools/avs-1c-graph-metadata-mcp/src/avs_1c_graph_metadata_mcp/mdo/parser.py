"""Parse EDT .mdo (mdclass XML) into structured metadata objects."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from avs_1c_graph_metadata_mcp.mdo.paths import build_full_name, type_info_for_path
from avs_1c_graph_metadata_mcp.mdo.types import MetadataField, MetadataObject, TabularSection

LOCALE_RU = "ru"

OBJECT_FIELD_TAGS = frozenset(
    {"attributes", "dimensions", "resources", "standardAttributes"}
)


def _local_tag(element: ET.Element) -> str:
    tag = element.tag
    if "}" in tag:
        return tag.rsplit("}", 1)[-1]
    return tag


def _child_text(parent: ET.Element, tag: str) -> str:
    for child in parent:
        if _local_tag(child) == tag:
            return (child.text or "").strip()
    return ""


def _localized_text(parent: ET.Element, tag: str, locale: str = LOCALE_RU) -> str:
    for block in parent:
        if _local_tag(block) != tag:
            continue
        key = _child_text(block, "key")
        value = _child_text(block, "value")
        if key == locale and value:
            return value
        if not key and value:
            return value
    return ""


def _object_level_comment(root: ET.Element) -> str:
    for child in root:
        if _local_tag(child) == "comment":
            return (child.text or "").strip()
    return ""


def _format_type(type_elem: ET.Element | None) -> tuple[list[str], str]:
    if type_elem is None:
        return [], ""

    types: list[str] = []
    for child in type_elem:
        if _local_tag(child) == "types" and child.text:
            types.append(child.text.strip())

    parts: list[str] = []
    if types:
        parts.append(", ".join(types))

    for child in type_elem:
        ltag = _local_tag(child)
        if ltag == "stringQualifiers":
            length = _child_text(child, "length")
            if length:
                parts.append(f"Строка({length})")
        elif ltag == "numberQualifiers":
            precision = _child_text(child, "precision")
            scale = _child_text(child, "scale")
            if precision:
                parts.append(f"Число({precision},{scale or '0'})")
        elif ltag == "dateQualifiers":
            parts.append("Дата")

    description = types[0] if len(types) == 1 else (" | ".join(types) if types else "")
    if parts and description:
        extra = [p for p in parts if p not in description]
        if extra:
            description = f"{description} [{', '.join(extra)}]"
    elif parts:
        description = ", ".join(parts)

    return types, description


def _parse_field_element(elem: ET.Element) -> MetadataField:
    name = _child_text(elem, "name")
    synonym = _localized_text(elem, "synonym")
    comment = ""
    for child in elem:
        if _local_tag(child) == "comment":
            comment = (child.text or "").strip()
            break

    type_elem = None
    for child in elem:
        if _local_tag(child) == "type":
            type_elem = child
            break

    types, type_desc = _format_type(type_elem)
    return MetadataField(
        name=name,
        synonym=synonym,
        comment=comment,
        types=types,
        type_description=type_desc,
    )


def _parse_fields(parent: ET.Element, tag: str) -> list[MetadataField]:
    fields: list[MetadataField] = []
    for child in parent:
        if _local_tag(child) == tag:
            parsed = _parse_field_element(child)
            if parsed.name:
                fields.append(parsed)
    return fields


def _parse_tabular_sections(root: ET.Element) -> list[TabularSection]:
    sections: list[TabularSection] = []
    for child in root:
        if _local_tag(child) != "tabularSections":
            continue
        name = _child_text(child, "name")
        if not name:
            continue
        synonym = _localized_text(child, "synonym")
        attrs = _parse_fields(child, "attributes")
        sections.append(TabularSection(name=name, synonym=synonym, attributes=attrs))
    return sections


def parse_mdo_file(mdo_path: Path, source_root: Path | None = None) -> MetadataObject | None:
    """Parse a single .mdo file. Returns None if invalid or without name."""
    try:
        tree = ET.parse(mdo_path)
    except ET.ParseError:
        return None

    root = tree.getroot()
    root_tag = _local_tag(root)
    name = _child_text(root, "name")
    if not name:
        return None

    src = source_root or mdo_path.parent.parent
    prefix, _singular, plural = type_info_for_path(mdo_path, src, root_tag)
    full_name = build_full_name(prefix, name)

    return MetadataObject(
        name=name,
        full_name=full_name,
        object_type=prefix,
        object_type_plural=plural,
        synonym=_localized_text(root, "synonym"),
        comment=_object_level_comment(root),
        explanation=_localized_text(root, "explanation"),
        mdo_path=str(mdo_path.resolve()),
        root_tag=root_tag,
        attributes=_parse_fields(root, "attributes"),
        dimensions=_parse_fields(root, "dimensions"),
        resources=_parse_fields(root, "resources"),
        tabular_sections=_parse_tabular_sections(root),
    )
