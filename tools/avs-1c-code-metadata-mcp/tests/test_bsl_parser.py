"""Tests for BSL parser."""

from __future__ import annotations

import unittest
from pathlib import Path

from avs_1c_code_metadata_mcp.bsl.parser import parse_module

FIXTURE = (
    Path(__file__).parent / "fixtures" / "mini_src" / "CommonModules" / "ТестМодуль" / "Module.bsl"
)


class TestBslParser(unittest.TestCase):
    def test_routines_and_regions(self) -> None:
        content = FIXTURE.read_text(encoding="utf-8")
        structure = parse_module(content)
        self.assertEqual(len(structure.procedures), 1)
        self.assertEqual(structure.procedures[0].name, "ОбработкаПроведения")
        self.assertTrue(structure.procedures[0].export)
        self.assertEqual(len(structure.functions), 1)
        self.assertEqual(structure.functions[0].name, "ПолучитьЗначение")
        self.assertGreaterEqual(len(structure.regions), 1)


if __name__ == "__main__":
    unittest.main()
