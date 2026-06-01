"""Tests for git diff and incremental reindex (TZ §6.2)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from avs_1c_code_metadata_mcp.config import Settings
from avs_1c_code_metadata_mcp.index.bundle import IndexBundle
from avs_1c_code_metadata_mcp.index.full_indexer import FullIndexer
from avs_1c_code_metadata_mcp.index.git_tracker import GitTracker
from avs_1c_code_metadata_mcp.index.reindex_coordinator import ReindexCoordinator
from avs_1c_code_metadata_mcp.manifest import Manifest

_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "mini_src"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _git_head(cwd: Path) -> str:
    proc = subprocess.run(
        ["git", "-C", str(cwd), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


@unittest.skipUnless(shutil.which("git"), "git not in PATH")
class TestGitTracker(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.src = self.repo / "mini" / "src"
        shutil.copytree(_FIXTURES, self.src)
        _git(self.repo, "init")
        _git(self.repo, "config", "user.email", "test@test")
        _git(self.repo, "config", "user.name", "Test")
        _git(self.repo, "config", "core.quotepath", "false")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "initial")
        self.commit1 = _git_head(self.repo)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_diff_detects_bsl_change(self) -> None:
        bsl = next(self.src.rglob("Module.bsl"))
        bsl.write_text(bsl.read_text(encoding="utf-8") + "\n// delta\n", encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "bsl change")

        tracker = GitTracker(self.src, self.repo)
        self.assertTrue(tracker.available)
        changes = tracker.diff_since(self.commit1)
        self.assertIsNotNone(changes)
        assert changes is not None
        self.assertGreater(changes.total_files, 0)
        self.assertTrue(changes.bsl_modified or changes.bsl_added)


@unittest.skipUnless(shutil.which("git"), "git not in PATH")
class TestIncrementalReindex(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.src = self.repo / "proj" / "src"
        shutil.copytree(_FIXTURES, self.src)
        self.index_dir = self.repo / "index"
        self.index_dir.mkdir()
        _git(self.repo, "init")
        _git(self.repo, "config", "user.email", "test@test")
        _git(self.repo, "config", "user.name", "Test")
        _git(self.repo, "config", "core.quotepath", "false")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "initial")
        self.commit1 = _git_head(self.repo)

        db = self.index_dir / "fts" / "metadata.db"
        bundle = IndexBundle(db)
        FullIndexer(self.src, bundle).full_reindex()
        bundle.close()

        self.settings = Settings(
            project_id="test",
            source_root=self.src,
            index_path=self.index_dir,
            git_repo_root=self.repo,
            mcp_host="127.0.0.1",
            mcp_port=8010,
        )
        self.manifest = Manifest.default("test", str(self.src))
        self.manifest.last_indexed_commit = self.commit1
        self.manifest.last_full_reindex_at = "2026-05-20T08:00:00+00:00"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_incremental_after_mdo_edit(self) -> None:
        mdo = self.src / "Catalogs" / "ТестСправочник" / "ТестСправочник.mdo"
        text = mdo.read_text(encoding="utf-8")
        mdo.write_text(
            text.replace("Комментарий объекта уровня конфигурации", "Комментарий изменён", 1),
            encoding="utf-8",
        )
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "mdo edit")

        bundle = IndexBundle(self.settings.metadata_db_path)
        before = bundle.metadata.object_count()
        coord = ReindexCoordinator(self.settings, bundle)
        result = coord.incremental_reindex(self.manifest)
        after = bundle.metadata.object_count()
        bundle.close()

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["mode"], "incremental")
        self.assertGreater(result.get("files_changed", 0), 0)
        self.assertEqual(self.manifest.last_indexed_commit, _git_head(self.repo))
        self.assertEqual(before, after, "object count must not grow on mdo update at same path")

    def test_force_false_auto_full_when_empty(self) -> None:
        empty_index = self.repo / "index2"
        empty_index.mkdir()
        db = empty_index / "fts" / "metadata.db"
        bundle = IndexBundle(db)
        settings = Settings(
            project_id="test",
            source_root=self.src,
            index_path=empty_index,
            git_repo_root=self.repo,
            mcp_host="127.0.0.1",
            mcp_port=8010,
        )
        manifest = Manifest.default("test", str(self.src))
        coord = ReindexCoordinator(settings, bundle)
        result = coord.run_reindex(manifest, force=False)
        bundle.close()

        self.assertEqual(result["mode"], "full")
        self.assertTrue(result.get("auto_full"))
        check = IndexBundle(db)
        self.assertGreater(check.metadata.object_count(), 0)
        check.close()

    def test_incremental_returns_need_full_when_commit_not_ancestor(self) -> None:
        # create side branch with another history line
        _git(self.repo, "checkout", "-b", "feature")
        mdo = self.src / "Catalogs" / "ТестСправочник" / "ТестСправочник.mdo"
        mdo.write_text(mdo.read_text(encoding="utf-8") + "\n<!-- feature -->\n", encoding="utf-8")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "feature change")
        feature_head = _git_head(self.repo)
        _git(self.repo, "checkout", "master")

        bundle = IndexBundle(self.settings.metadata_db_path)
        coord = ReindexCoordinator(self.settings, bundle)
        # last indexed commit from feature branch, current HEAD on master
        self.manifest.last_indexed_commit = feature_head
        result = coord.incremental_reindex(self.manifest)
        bundle.close()

        self.assertEqual(result["status"], "need_full")
        self.assertIn("not an ancestor", result.get("message", ""))

    def test_full_reindex_uses_snapshot_commit_override(self) -> None:
        override_commit = self.commit1
        settings = Settings(
            project_id="test",
            source_root=self.src,
            index_path=self.index_dir,
            git_repo_root=self.repo,
            mcp_host="127.0.0.1",
            mcp_port=8010,
            reindex_snapshot_commit=override_commit,
        )
        bundle = IndexBundle(settings.metadata_db_path)
        coord = ReindexCoordinator(settings, bundle)
        manifest = Manifest.default("test", str(self.src))
        result = coord.full_reindex(manifest)
        bundle.close()

        self.assertEqual(manifest.last_indexed_commit, override_commit)
        self.assertEqual(result.get("indexed_commit"), override_commit)


if __name__ == "__main__":
    unittest.main()
