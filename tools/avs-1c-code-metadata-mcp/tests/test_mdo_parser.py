"""Tests for .mdo parser."""

from __future__ import annotations

import unittest
from pathlib import Path

from avs_1c_code_metadata_mcp.mdo.parser import parse_mdo_file

FIXTURES = Path(__file__).parent / "fixtures" / "mini_src"


class TestMdoParser(unittest.TestCase):
    def test_catalog_attributes_and_tabular(self) -> None:
        path = FIXTURES / "Catalogs" / "ТестСправочник" / "ТестСправочник.mdo"
        obj = parse_mdo_file(path, FIXTURES)
        self.assertIsNotNone(obj)
        assert obj is not None
        self.assertEqual(obj.full_name, "Справочник.ТестСправочник")
        self.assertEqual(obj.synonym, "Тестовый справочник для MCP")
        self.assertEqual(obj.comment, "Комментарий объекта уровня конфигурации")
        self.assertEqual(len(obj.attributes), 1)
        self.assertEqual(obj.attributes[0].name, "КодПоле")
        self.assertIn("String", obj.attributes[0].types)
        self.assertEqual(len(obj.tabular_sections), 1)
        self.assertEqual(obj.tabular_sections[0].name, "СтрокиТЧ")
        self.assertEqual(len(obj.tabular_sections[0].attributes), 1)

    def test_accumulation_register_dimensions_resources(self) -> None:
        path = FIXTURES / "AccumulationRegisters" / "ТестРегистр" / "ТестРегистр.mdo"
        obj = parse_mdo_file(path, FIXTURES)
        self.assertIsNotNone(obj)
        assert obj is not None
        self.assertEqual(obj.full_name, "РегистрНакопления.ТестРегистр")
        self.assertEqual(len(obj.resources), 1)
        self.assertEqual(obj.resources[0].name, "Сумма")
        self.assertEqual(len(obj.dimensions), 1)
        self.assertEqual(obj.dimensions[0].types, ["CatalogRef.Организации"])


if __name__ == "__main__":
    unittest.main()
