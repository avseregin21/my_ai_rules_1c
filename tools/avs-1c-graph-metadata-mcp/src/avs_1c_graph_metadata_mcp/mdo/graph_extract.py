"""Extract graph edges and extra metadata from .mdo XML."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from avs_1c_graph_metadata_mcp.mdo.type_refs import metadata_type_to_qualified

_REGISTER_RECORD_TAGS = frozenset({"registerRecords", "registerRecord"})

_XML_TYPE_TO_PREFIX: dict[str, str] = {
    "AccumulationRegister": "РегистрНакопления",
    "InformationRegister": "РегистрСведений",
    "AccountingRegister": "РегистрБухгалтерии",
    "CalculationRegister": "РегистрРасчета",
    "Catalog": "Справочник",
    "Document": "Документ",
}


def _local_tag(element: ET.Element) -> str:
    tag = element.tag
    if "}" in tag:
        return tag.rsplit("}", 1)[-1]
    return tag


def extract_uuid(root: ET.Element) -> str:
    return (root.attrib.get("uuid") or "").strip()


def register_record_to_qualified(text: str) -> str | None:
    text = (text or "").strip()
    if not text:
        return None
    if text.startswith("cfg:"):
        text = text[4:]
    if "." in text:
        prefix, name = text.split(".", 1)
        mapped = _XML_TYPE_TO_PREFIX.get(prefix)
        if mapped and name:
            return f"{mapped}.{name}"
    return metadata_type_to_qualified(text)


def extract_register_records(root: ET.Element) -> list[str]:
    registers: list[str] = []
    seen: set[str] = set()
    for child in root.iter():
        if _local_tag(child) not in _REGISTER_RECORD_TAGS:
            continue
        text = (child.text or "").strip()
        if not text:
            for sub in child:
                sub_text = (sub.text or "").strip()
                if sub_text:
                    text = sub_text
                    break
        qualified = register_record_to_qualified(text)
        if qualified and qualified not in seen:
            seen.add(qualified)
            registers.append(qualified)
    return registers


def list_forms_for_object(mdo_path: Path) -> list[str]:
    forms_dir = mdo_path.parent / "Forms"
    if not forms_dir.is_dir():
        return []
    names: list[str] = []
    for form_dir in sorted(forms_dir.iterdir()):
        if form_dir.is_dir():
            names.append(form_dir.name)
        elif form_dir.suffix.lower() == ".xml" and form_dir.stem != "Form":
            names.append(form_dir.stem)
    return names


def parse_event_subscription(mdo_path: Path, source_root: Path) -> dict | None:
    try:
        tree = ET.parse(mdo_path)
    except ET.ParseError:
        return None
    root = tree.getroot()
    if _local_tag(root) != "EventSubscription":
        return None
    name = ""
    handler = ""
    source_filter = ""
    for child in root:
        ltag = _local_tag(child)
        if ltag == "name":
            name = (child.text or "").strip()
        elif ltag == "handler":
            handler = (child.text or "").strip()
        elif ltag == "source":
            source_filter = (child.text or "").strip()
    if not name:
        return None
    rel = str(mdo_path.resolve())
    try:
        rel = str(mdo_path.resolve().relative_to(source_root.resolve()))
    except ValueError:
        pass
    return {
        "name": name,
        "full_name": f"ПодпискаНаСобытие.{name}",
        "handler": handler,
        "source": source_filter,
        "mdo_path": rel.replace("\\", "/"),
    }
