"""Tests for per-routine embedding chunks."""

from __future__ import annotations

import unittest
from pathlib import Path

from avs_1c_code_metadata_mcp.bsl.routine_chunks import routines_for_embedding
from avs_1c_code_metadata_mcp.embeddings.text import routine_embed_text, routine_vector_id

FIXTURE_MODULE = (
    Path(__file__).parent / "fixtures" / "mini_src" / "CommonModules" / "ТестМодуль" / "Module.bsl"
)


class TestRoutineChunks(unittest.TestCase):
    def test_routines_extracted_from_fixture(self) -> None:
        content = FIXTURE_MODULE.read_text(encoding="utf-8")
        rows = routines_for_embedding(
            "CommonModules/ТестМодуль/Module.bsl",
            "CommonModules/ТестМодуль/Module.bsl",
            content,
        )
        names = {r["routine_name"] for r in rows}
        self.assertIn("ОбработкаПроведения", names)
        self.assertIn("ПолучитьЗначение", names)
        self.assertEqual(len(rows), 2)

    def test_vector_id_stable(self) -> None:
        vid = routine_vector_id(
            "CommonModules/Тест/Module.bsl",
            "procedure",
            "Тест",
        )
        self.assertEqual(vid, "CommonModules/Тест/Module.bsl#procedure:Тест")

    def test_embed_text_contains_routine_name(self) -> None:
        text = routine_embed_text(
            "M.bsl",
            "ОбработкаПроведения",
            "procedure",
            "Процедура ОбработкаПроведения() Экспорт",
        )
        self.assertIn("ОбработкаПроведения", text)
        self.assertIn("M.bsl", text)


if __name__ == "__main__":
    unittest.main()
