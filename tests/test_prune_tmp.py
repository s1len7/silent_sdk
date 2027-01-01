"""Regression tests for repo-doctor --prune-tmp (dry-run default, --apply deletes)."""

import contextlib
import io
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL_DIR = ROOT / "tools" / "repo-doctor"
sys.path.insert(0, str(TOOL_DIR))

import prune_tmp  # noqa: E402

DOCTOR_PY = str(TOOL_DIR / "doctor.py")
NOW = 2_000_000_000.0


def set_age(path, days, now=NOW):
    """Set mtime of path and every descendant (without following symlinks)."""
    stamp = now - days * 86400
    paths = [path]
    for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
        for name in dirnames + filenames:
            paths.append(pathlib.Path(dirpath) / name)
    for p in reversed(paths):
        os.utime(p, (stamp, stamp), follow_symlinks=False)


def run_prune(root, **kwargs):
    out = io.StringIO()
    kwargs.setdefault("now", NOW)
    code = prune_tmp.run(root, out=out, **kwargs)
    return code, out.getvalue()


def make_work_dir(root, name, days, size=0, now=NOW):
    d = pathlib.Path(root) / "tmp" / name
    d.mkdir(parents=True)
    (d / "work.txt").write_bytes(b"x" * size if size else b"work")
    set_age(d, days, now=now)
    return d


class PruneTmpTest(unittest.TestCase):
    def test_dry_run_reports_expired_without_deleting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            old = make_work_dir(root, "old_job", 8, size=2048)
            fresh = make_work_dir(root, "fresh_job", 2)
            code, out = run_prune(root)
            self.assertEqual(code, 0)
            self.assertIn("- expired: tmp/old_job", out)
            self.assertIn("8.0 days old", out)
            self.assertIn("2.0 KB", out)
            self.assertIn("dry-run — nothing deleted", out)
            self.assertNotIn("deleted:", out)
            self.assertNotIn("tmp/fresh_job", out)
            self.assertIn("1 expired", out)
            self.assertTrue(old.exists())
            self.assertTrue((old / "work.txt").exists())
            self.assertTrue(fresh.exists())

    def test_apply_deletes_only_expired(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            old = make_work_dir(root, "old_job", 8)
            fresh = make_work_dir(root, "fresh_job", 6)
            code, out = run_prune(root, apply=True)
            self.assertEqual(code, 0)
            self.assertIn("- deleted: tmp/old_job", out)
            self.assertIn("1 deleted", out)
            self.assertFalse(old.exists())
            self.assertTrue(fresh.exists())
            self.assertTrue((fresh / "work.txt").exists())

    def test_protected_dirs_and_hidden_entries_are_never_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            reports = make_work_dir(root, "reports", 30)
            logs = make_work_dir(root, "logs", 30)
            gitkeep = root / "tmp" / ".gitkeep"
            gitkeep.write_text("", encoding="utf-8")
            set_age(gitkeep, 30)
            code, out = run_prune(root, apply=True, ttl_days=1)
            self.assertEqual(code, 0)
            self.assertTrue(reports.exists())
            self.assertTrue((reports / "work.txt").exists())
            self.assertTrue(logs.exists())
            self.assertTrue(gitkeep.exists())
            self.assertNotIn("expired: tmp/reports", out)
            self.assertNotIn("expired: tmp/logs", out)
            self.assertIn("0 deleted", out)
            self.assertIn("protected: tmp/reports, tmp/logs, hidden entries", out)

    def test_symlink_entries_are_skipped_and_targets_left_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "tmp").mkdir()
            outside = root / "outside"
            outside.mkdir()
            (outside / "keep.txt").write_text("keep", encoding="utf-8")
            set_age(outside, 30)
            link = root / "tmp" / "escape_link"
            link.symlink_to(outside, target_is_directory=True)

            old = make_work_dir(root, "old_job", 30)
            nested_link = old / "nested_link"
            nested_link.symlink_to(outside, target_is_directory=True)

            code, out = run_prune(root, apply=True)
            self.assertEqual(code, 0)
            self.assertIn("- skipped symlink: tmp/escape_link", out)
            self.assertTrue(link.is_symlink())
            self.assertTrue((outside / "keep.txt").exists())
            self.assertFalse(old.exists())
            self.assertTrue((outside / "keep.txt").exists())

    def test_symlinked_tmp_root_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            outside = root / "outside"
            outside.mkdir()
            victim = outside / "victim"
            victim.mkdir()
            (victim / "keep.txt").write_text("keep", encoding="utf-8")
            set_age(victim, 30)
            (root / "tmp").symlink_to(outside, target_is_directory=True)

            code, out = run_prune(root, apply=True)
            self.assertEqual(code, 1)
            self.assertIn("tmp/ is a symlink", out)
            self.assertTrue((victim / "keep.txt").exists())

    def test_ttl_days_option_changes_cutoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            make_work_dir(root, "three_days", 3)
            code, out = run_prune(root)
            self.assertEqual(code, 0)
            self.assertIn("0 expired", out)
            code, out = run_prune(root, ttl_days=2)
            self.assertEqual(code, 0)
            self.assertIn("- expired: tmp/three_days", out)
            self.assertIn("1 expired", out)

    def test_missing_tmp_dir_is_clean_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_prune(tmp, apply=True)
            self.assertEqual(code, 0)
            self.assertIn("tmp/ not found", out)

    def test_doctor_cli_dispatches_prune_tmp(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            real_now = time.time()
            old = make_work_dir(root, "old_job", 8, now=real_now)
            fresh = make_work_dir(root, "fresh_job", 2, now=real_now)

            done = subprocess.run(
                [sys.executable, DOCTOR_PY, "--prune-tmp", tmp],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("tmp prune:", done.stdout)
            self.assertIn("dry-run — nothing deleted", done.stdout)
            self.assertTrue(old.exists())
            self.assertTrue(fresh.exists())

            done = subprocess.run(
                [sys.executable, DOCTOR_PY, "--prune-tmp", tmp, "--apply", "--ttl-days", "7"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("- deleted: tmp/old_job", done.stdout)
            self.assertFalse(old.exists())
            self.assertTrue(fresh.exists())


if __name__ == "__main__":
    unittest.main()
