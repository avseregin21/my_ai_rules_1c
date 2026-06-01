"""EDT .mdo metadata parsing."""

from avs_1c_code_metadata_mcp.mdo.parser import parse_mdo_file
from avs_1c_code_metadata_mcp.mdo.types import MetadataField, MetadataObject, TabularSection

__all__ = [
    "MetadataField",
    "MetadataObject",
    "TabularSection",
    "parse_mdo_file",
]
