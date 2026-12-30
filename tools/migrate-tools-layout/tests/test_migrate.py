"""migrate.py 단위 테스트."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import migrate as mod  # noqa: E402


class MigrateTests(unittest.TestCase):
    def test_dry_run_moves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tool = root / "sample"
            (tool / "logs").mkdir(parents=True)
            (tool / "logs" / "app.log").write_text("hi", encoding="utf-8")
            (tool / "run.jsonl").write_text("{}", encoding="utf-8")

            rc = mod.migrate_all(root, apply=False)
            self.assertEqual(rc, 0)
            self.assertTrue((tool / "logs" / "app.log").exists())
            self.assertTrue((tool / "run.jsonl").exists())
            self.assertFalse((tool / ".runtime").exists())

    def test_apply_moves_files_and_updates_gitignore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tool = root / "sample"
            (tool / "logs").mkdir(parents=True)
            (tool / "state").mkdir(parents=True)
            (tool / "output").mkdir(parents=True)
            (tool / "logs" / "a.log").write_text("log", encoding="utf-8")
            (tool / "state" / "cursor.json").write_text("{}", encoding="utf-8")
            (tool / "output" / "report.csv").write_text("x", encoding="utf-8")
            (tool / "extra.jsonl").write_text("{}", encoding="utf-8")

            rc = mod.migrate_all(root, apply=True)
            self.assertEqual(rc, 0)
            self.assertTrue((tool / ".runtime" / "logs" / "a.log").exists())
            self.assertTrue((tool / ".runtime" / "logs" / "extra.jsonl").exists())
            self.assertTrue((tool / ".runtime" / "state" / "cursor.json").exists())
            self.assertTrue((tool / ".runtime" / "output" / "report.csv").exists())
            self.assertFalse((tool / "logs").exists())
            self.assertIn(".runtime/", (tool / ".gitignore").read_text(encoding="utf-8"))

    def test_log_helpers_use_canonical_silent_log_api(self):
        self.assertTrue(hasattr(mod, "silent_log"))
        with mock.patch.object(mod.silent_log, "log") as log:
            mod.log_info("hello")
            mod.log_warn("careful")
        log.assert_has_calls([mock.call("info", "hello"), mock.call("warn", "careful")])

    def test_skip_existing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tool = root / "sample"
            (tool / "logs").mkdir(parents=True)
            (tool / ".runtime" / "logs").mkdir(parents=True)
            (tool / "logs" / "a.log").write_text("old", encoding="utf-8")
            (tool / ".runtime" / "logs" / "a.log").write_text("new", encoding="utf-8")

            mod.migrate_all(root, apply=True)
            self.assertEqual((tool / ".runtime" / "logs" / "a.log").read_text(encoding="utf-8"), "new")
            self.assertEqual((tool / "logs" / "a.log").read_text(encoding="utf-8"), "old")


if __name__ == "__main__":
    unittest.main()
