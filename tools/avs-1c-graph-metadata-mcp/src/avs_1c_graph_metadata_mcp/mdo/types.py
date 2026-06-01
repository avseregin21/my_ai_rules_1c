"""Dataclasses for parsed EDT metadata."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MetadataField:
    name: str
    synonym: str = ""
    comment: str = ""
    types: list[str] = field(default_factory=list)
    type_description: str = ""


@dataclass
class TabularSection:
    name: str
    synonym: str = ""
    attributes: list[MetadataField] = field(default_factory=list)


@dataclass
class MetadataObject:
    name: str
    full_name: str
    object_type: str
    object_type_plural: str
    synonym: str = ""
    comment: str = ""
    explanation: str = ""
    mdo_path: str = ""
    root_tag: str = ""
    attributes: list[MetadataField] = field(default_factory=list)
    dimensions: list[MetadataField] = field(default_factory=list)
    resources: list[MetadataField] = field(default_factory=list)
    tabular_sections: list[TabularSection] = field(default_factory=list)

    def to_details_dict(self) -> dict:
        return {
            "full_name": self.full_name,
            "name": self.name,
            "object_type": self.object_type,
            "synonym": self.synonym,
            "comment": self.comment,
            "explanation": self.explanation,
            "mdo_path": self.mdo_path,
            "attributes": [_field_dict(f) for f in self.attributes],
            "dimensions": [_field_dict(f) for f in self.dimensions],
            "resources": [_field_dict(f) for f in self.resources],
            "tabular_sections": [
                {
                    "name": ts.name,
                    "synonym": ts.synonym,
                    "attributes": [_field_dict(a) for a in ts.attributes],
                }
                for ts in self.tabular_sections
            ],
        }


def _field_dict(field: MetadataField) -> dict:
    return {
        "name": field.name,
        "synonym": field.synonym,
        "comment": field.comment,
        "types": field.types,
        "type": field.type_description,
    }
