"""safe_pull.py 안전 문 회귀 테스트.

진짜 임시 git 저장소(bare origin + seed + local clone)를 만들어 확인한다.
- 깨끗하게 뒤처짐: --apply면 fast-forward로 당기고, 기본은 미리보기만 한다.
- 로컬 변경이 겹치지 않음: 그대로 둔 채 pull한다. 이미 최신이면 dirty여도 up_to_date다.
- 로컬 변경이 겹침: 보관·pull·복원하고, 복원 충돌이면 원래 상태로 되돌린다.
- 앞서 있음/갈라짐: 거부하고 병합·리베이스하지 않는다.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location("safe_pull", ROOT / "safe_pull.py")
safe_pull_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(safe_pull_mod)

GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_TERMINAL_PROMPT": "0",
}
IDENTITY = ["-c", "user.name=Test User", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


def git(cwd, *args, check=True):
    res = subprocess.run(
        ["git", *IDENTITY, *args],
        cwd=str(cwd),
        env=GIT_ENV,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if check and res.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {res.stderr or res.stdout}")
    return res


def head_of(cwd, ref="HEAD"):
    return git(cwd, "rev-parse", ref).stdout.strip()


class SafePullTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.origin = self.base / "origin.git"
        git(self.base, "init", "--bare", "--initial-branch=main", str(self.origin))

        self.seed = self.base / "seed"
        git(self.base, "clone", str(self.origin), str(self.seed))
        (self.seed / "a.txt").write_text("one\n", encoding="utf-8")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-m", "initial")
        git(self.seed, "push", "origin", "main")

        self.local = self.base / "local"
        git(self.base, "clone", str(self.origin), str(self.local))

    def tearDown(self):
        self._tmp.cleanup()

    def _advance_origin(self, text, name="a.txt"):
        (self.seed / name).write_text(text, encoding="utf-8")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-m", f"origin {text.strip()}")
        git(self.seed, "push", "origin", "main")
        return head_of(self.seed)

    def test_clean_behind_dry_run_reports_behind_without_touching_head(self):
        before = head_of(self.local)
        remote = self._advance_origin("two\n")

        report = safe_pull_mod.safe_pull(str(self.local), branch="main", apply=False)

        self.assertEqual(report["status"], "behind")
        self.assertFalse(report["updated"])
        self.assertEqual(report["before"], before)
        self.assertEqual(report["after"], before)
        self.assertEqual(report["target"], remote)
        self.assertEqual(report["behind"], 1)
        self.assertEqual(head_of(self.local), before)
        self.assertEqual((self.local / "a.txt").read_text(encoding="utf-8"), "one\n")

    def test_clean_behind_apply_fast_forwards(self):
        before = head_of(self.local)
        remote = self._advance_origin("two\n")

        report = safe_pull_mod.safe_pull(str(self.local), branch="main", apply=True)

        self.assertEqual(report["status"], "updated")
        self.assertTrue(report["updated"])
        self.assertEqual(report["before"], before)
        self.assertEqual(report["after"], remote)
        self.assertEqual(head_of(self.local), remote)
        self.assertEqual((self.local / "a.txt").read_text(encoding="utf-8"), "two\n")

    def test_dirty_non_overlapping_file_is_kept_and_pull_applies(self):
        before = head_of(self.local)
        remote = self._advance_origin("two\n")
        (self.local / "scratch.txt").write_text("temp\n", encoding="utf-8")
        (self.local / "b.txt").write_text("local only\n", encoding="utf-8")

        report = safe_pull_mod.safe_pull(str(self.local), branch="main", apply=True)

        self.assertEqual(report["status"], "updated")
        self.assertTrue(report["dirty"])
        self.assertEqual(report["overlap_files"], [])
        self.assertFalse(report["stashed"])
        self.assertEqual(report["before"], before)
        self.assertEqual(report["after"], remote)
        self.assertEqual((self.local / "a.txt").read_text(encoding="utf-8"), "two\n")
        self.assertEqual((self.local / "scratch.txt").read_text(encoding="utf-8"), "temp\n")
        self.assertEqual((self.local / "b.txt").read_text(encoding="utf-8"), "local only\n")

    def test_dirty_overlapping_file_is_stashed_pulled_and_restored(self):
        # 들어올 변경과 로컬 변경이 같은 파일의 다른 줄이면 보관·복원으로 합쳐진다.
        (self.seed / "a.txt").write_text("one\nseed-line\n", encoding="utf-8")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-m", "seed line")
        git(self.seed, "push", "origin", "main")
        git(self.local, "pull", "--ff-only", "origin", "main")
        remote = self._advance_origin("one\nseed-line\nremote-tail\n")
        (self.local / "a.txt").write_text("local-head\nseed-line\n", encoding="utf-8")

        report = safe_pull_mod.safe_pull(str(self.local), branch="main", apply=True)

        self.assertEqual(report["status"], "updated")
        self.assertEqual(report["overlap_files"], ["a.txt"])
        self.assertTrue(report["stashed"])
        self.assertTrue(report["restored"])
        self.assertEqual(head_of(self.local), remote)
        self.assertEqual(
            (self.local / "a.txt").read_text(encoding="utf-8"),
            "local-head\nseed-line\nremote-tail\n",
        )
        self.assertEqual(git(self.local, "stash", "list").stdout, "")

    def test_dirty_overlapping_conflict_rolls_back_and_restores_local_edit(self):
        before = head_of(self.local)
        self._advance_origin("two\n")
        (self.local / "a.txt").write_text("uncommitted local edit\n", encoding="utf-8")
        (self.local / "keep.txt").write_text("keep me\n", encoding="utf-8")

        report = safe_pull_mod.safe_pull(str(self.local), branch="main", apply=True)

        self.assertEqual(report["status"], "conflict")
        self.assertFalse(report["updated"])
        self.assertTrue(report["stashed"])
        self.assertTrue(report["restored"])
        self.assertEqual(report["before"], before)
        self.assertEqual(report["after"], before)
        self.assertEqual(head_of(self.local), before)
        self.assertEqual(
            (self.local / "a.txt").read_text(encoding="utf-8"),
            "uncommitted local edit\n",
        )
        self.assertEqual((self.local / "keep.txt").read_text(encoding="utf-8"), "keep me\n")
        self.assertEqual(git(self.local, "stash", "list").stdout, "")

    def test_untracked_file_overlapping_incoming_new_file_rolls_back(self):
        before = head_of(self.local)
        self._advance_origin("from remote\n", name="new.txt")
        (self.local / "new.txt").write_text("local untracked\n", encoding="utf-8")

        report = safe_pull_mod.safe_pull(str(self.local), branch="main", apply=True)

        self.assertEqual(report["status"], "conflict")
        self.assertEqual(head_of(self.local), before)
        self.assertEqual(
            (self.local / "new.txt").read_text(encoding="utf-8"), "local untracked\n"
        )
        self.assertEqual(git(self.local, "stash", "list").stdout, "")

    def test_dirty_tree_already_up_to_date_reports_up_to_date(self):
        before = head_of(self.local)
        (self.local / "scratch.txt").write_text("temp\n", encoding="utf-8")

        report = safe_pull_mod.safe_pull(str(self.local), branch="main", apply=True)

        self.assertEqual(report["status"], "up_to_date")
        self.assertTrue(report["dirty"])
        self.assertEqual(head_of(self.local), before)

    def test_no_autostash_refuses_dirty_tree(self):
        before = head_of(self.local)
        self._advance_origin("two\n")
        (self.local / "a.txt").write_text("dirty\n", encoding="utf-8")

        report = safe_pull_mod.safe_pull(
            str(self.local), branch="main", apply=True, autostash=False
        )

        self.assertEqual(report["status"], "dirty")
        self.assertEqual(head_of(self.local), before)
        self.assertEqual((self.local / "a.txt").read_text(encoding="utf-8"), "dirty\n")

    def test_ahead_is_refused_as_diverged(self):
        before = head_of(self.local)
        (self.local / "a.txt").write_text("local ahead\n", encoding="utf-8")
        git(self.local, "add", "-A")
        git(self.local, "commit", "-m", "local ahead")
        local_head = head_of(self.local)

        report = safe_pull_mod.safe_pull(str(self.local), branch="main", apply=True)

        self.assertEqual(report["status"], "diverged")
        self.assertEqual(report["relation"], "ahead")
        self.assertEqual(report["ahead"], 1)
        self.assertEqual(report["behind"], 0)
        self.assertEqual(report["before"], local_head)
        self.assertEqual(head_of(self.local), local_head)
        self.assertNotEqual(head_of(self.local), before)

    def test_diverged_branches_are_refused_without_merge_or_rebase(self):
        (self.local / "a.txt").write_text("local side\n", encoding="utf-8")
        git(self.local, "add", "-A")
        git(self.local, "commit", "-m", "local side")
        local_head = head_of(self.local)
        self._advance_origin("remote side\n")

        report = safe_pull_mod.safe_pull(str(self.local), branch="main", apply=True)

        self.assertEqual(report["status"], "diverged")
        self.assertEqual(report["relation"], "diverged")
        self.assertEqual(report["ahead"], 1)
        self.assertEqual(report["behind"], 1)
        self.assertEqual(report["before"], local_head)
        self.assertEqual(head_of(self.local), local_head)
        self.assertEqual((self.local / "a.txt").read_text(encoding="utf-8"), "local side\n")

    def test_up_to_date_is_a_no_op(self):
        before = head_of(self.local)

        report = safe_pull_mod.safe_pull(str(self.local), branch="main", apply=True)

        self.assertEqual(report["status"], "up_to_date")
        self.assertFalse(report["updated"])
        self.assertEqual(report["before"], before)
        self.assertEqual(report["after"], before)
        self.assertEqual(report["ahead"], 0)
        self.assertEqual(report["behind"], 0)
        self.assertEqual(head_of(self.local), before)

    def test_non_git_directory_reports_error(self):
        plain = self.base / "plain"
        plain.mkdir()

        report = safe_pull_mod.safe_pull(str(plain), branch="main", apply=True)

        self.assertEqual(report["status"], "error")
        self.assertIn("not_a_git_repo", report["message"])

    def test_cli_prints_json_and_exits_one_for_conflict_and_error(self):
        self._advance_origin("two\n")
        (self.local / "a.txt").write_text("dirty\n", encoding="utf-8")

        ok = subprocess.run(
            [sys.executable, str(ROOT / "safe_pull.py"), "--repo", str(self.local), "--branch", "main", "--apply"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(ok.returncode, 1)
        self.assertEqual(json.loads(ok.stdout)["status"], "conflict")

        plain = self.base / "plain"
        plain.mkdir()
        bad = subprocess.run(
            [sys.executable, str(ROOT / "safe_pull.py"), "--repo", str(plain)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(json.loads(bad.stdout)["status"], "error")


if __name__ == "__main__":
    unittest.main()
