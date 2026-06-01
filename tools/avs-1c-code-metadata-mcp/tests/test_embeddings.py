"""Unit tests for embeddings, vector store, and hybrid search (mock provider)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from avs_1c_code_metadata_mcp.embeddings.mock import MockEmbeddingClient
from avs_1c_code_metadata_mcp.embeddings.text import metadata_embed_text, routine_embed_text
from avs_1c_code_metadata_mcp.index.bsl_indexer import BslIndexer
from avs_1c_code_metadata_mcp.index.bsl_store import BslStore
from avs_1c_code_metadata_mcp.index.metadata_indexer import MetadataIndexer
from avs_1c_code_metadata_mcp.index.store import MetadataStore
from avs_1c_code_metadata_mcp.index.vector_indexer import VectorIndexer
from avs_1c_code_metadata_mcp.index.vector_store import VectorStore
from avs_1c_code_metadata_mcp.tools.code import codesearch
from avs_1c_code_metadata_mcp.tools.hybrid_search import merge_metadata_hits
from avs_1c_code_metadata_mcp.tools.metadata import metadatasearch

FIXTURES = Path(__file__).parent / "fixtures" / "mini_src"


class TestEmbeddingText(unittest.TestCase):
    def test_metadata_text_includes_full_name(self) -> None:
        text = metadata_embed_text(
            full_name="Справочник.Тест",
            name="Тест",
            synonym="Тестовый",
            comment="",
            explanation="",
        )
        self.assertIn("Справочник.Тест", text)
        self.assertIn("Тестовый", text)

    def test_routine_text_includes_path_and_name(self) -> None:
        text = routine_embed_text(
            "CommonModules/X/Module.bsl",
            "Тест",
            "procedure",
            "Процедура Тест()",
        )
        self.assertIn("CommonModules/X/Module.bsl", text)
        self.assertIn("Тест", text)


class TestMockEmbeddingsDeterministic(unittest.TestCase):
    def test_same_text_same_vector(self) -> None:
        client = MockEmbeddingClient()
        a = client.embed(["hello"])[0]
        b = client.embed(["hello"])[0]
        self.assertEqual(a, b)

    def test_different_text_different_vector(self) -> None:
        client = MockEmbeddingClient()
        a = client.embed(["alpha"])[0]
        b = client.embed(["beta"])[0]
        self.assertNotEqual(a, b)


class TestVectorIndexerAndHybrid(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        base = Path(self._tmpdir.name)
        self.db_path = base / "metadata.db"
        self.vectors_path = base / "vectors"
        self.meta_store = MetadataStore(self.db_path)
        self.bsl_store = BslStore(self.db_path)
        MetadataIndexer(FIXTURES, self.meta_store).full_reindex()
        BslIndexer(FIXTURES, self.bsl_store).full_reindex()
        self.vector_store = VectorStore(self.vectors_path, MockEmbeddingClient())
        self.indexer = VectorIndexer(
            FIXTURES,
            self.meta_store,
            self.bsl_store,
            self.vector_store,
        )
        result = self.indexer.full_reindex()
        self.assertEqual(result["status"], "ok")
        self.assertGreater(result["vector_count"], 0)

    def tearDown(self) -> None:
        self.meta_store.close()
        self._tmpdir.cleanup()

    def test_vector_counts(self) -> None:
        self.assertGreater(self.vector_store.metadata_count(), 0)
        self.assertGreater(self.vector_store.bsl_count(), 0)

    def test_hybrid_metadata_search(self) -> None:
        raw = metadatasearch(
            self.meta_store,
            "тестовый справочник",
            limit=5,
            vector_store=self.vector_store,
            search_type="hybrid",
            alpha=0.5,
        )
        data = json.loads(raw)
        self.assertEqual(data["effective_search_type"], "hybrid")
        self.assertGreaterEqual(data["count"], 1)
        names = [r["full_name"] for r in data["results"]]
        self.assertIn("Справочник.ТестСправочник", names)

    def test_fts_only_unchanged_default(self) -> None:
        raw = metadatasearch(
            self.meta_store,
            "тестовый справочник",
            limit=5,
            vector_store=self.vector_store,
        )
        data = json.loads(raw)
        self.assertEqual(data["effective_search_type"], "fts_only")
        self.assertNotIn("note", data)

    def test_hybrid_codesearch_by_routine_name(self) -> None:
        raw = codesearch(
            self.bsl_store,
            "ОбработкаПроведения",
            limit=5,
            vector_store=self.vector_store,
            search_type="hybrid",
            alpha=0.4,
        )
        data = json.loads(raw)
        self.assertEqual(data["effective_search_type"], "hybrid")
        self.assertGreaterEqual(data["count"], 1)
        routines = [r.get("routine_name") for r in data["results"]]
        self.assertTrue(
            any(n == "ОбработкаПроведения" for n in routines if n),
            msg=f"expected routine in results: {data['results']}",
        )

    def test_disabled_vectors_fallback_note(self) -> None:
        disabled = VectorStore(self.vectors_path / "empty", None)
        raw = metadatasearch(
            self.meta_store,
            "тест",
            limit=5,
            vector_store=disabled,
            search_type="hybrid",
        )
        data = json.loads(raw)
        self.assertEqual(data["effective_search_type"], "fts_only")
        self.assertIn("note", data)

    def test_merge_metadata_hits_scores(self) -> None:
        fts = [{"full_name": "A", "object_type": "t", "name": "a", "synonym": "", "mdo_path": "", "rank": 0.1}]
        vec = [{"full_name": "B", "object_type": "t", "vector_score": 0.9}]
        merged = merge_metadata_hits(fts, vec, alpha=0.5, limit=10)
        keys = {h["full_name"] for h in merged}
        self.assertEqual(keys, {"A", "B"})


if __name__ == "__main__":
    unittest.main()
