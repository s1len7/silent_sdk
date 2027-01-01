"""Regression tests: `.silent/memory/` keeps accumulating local notes out of git.

Only the curated shared files are tracked (root .gitignore whitelist). Journals,
caches, raw logs and drafts created under `.silent/memory/` must stay ignored so
memory can grow without ever landing in a commit.
"""

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEMORY_DIR = ".silent/memory"
# Curated shared files only. Adding one requires the .gitignore negation entry
# and this allowlist (see .silent/memory/README.md).
TRACKED_ALLOWLIST = {"README.md", "TEMPLATE.md", "SHARED.md"}

IGNORED_PATHS = (
    ".silent/memory/episodes/2027-01-02-example.md",
    ".silent/memory/daily/2027-01-02.md",
    ".silent/memory/local/agent/cache.jsonl",
    ".silent/memory/local/agent/state.sqlite3",
    ".silent/memory/drafts/note.md",
    ".silent/memory/raw.jsonl",
    ".silent/memory/state.sqlite3",
    ".silent/memory/state.sqlite3-wal",
    ".silent/memory/MEMORY.md",
    ".silent/memory/notes.md",
)


def _is_ignored(path):
    result = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", path],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode == 0


class SilentMemoryGitignoreTests(unittest.TestCase):
    def test_accumulating_memory_paths_are_ignored(self):
        for path in IGNORED_PATHS:
            with self.subTest(path=path):
                self.assertTrue(_is_ignored(path), f"{path} should be ignored by .silent/memory/*")

    def test_curated_memory_files_are_not_ignored(self):
        for name in sorted(TRACKED_ALLOWLIST):
            path = f"{MEMORY_DIR}/{name}"
            with self.subTest(path=path):
                self.assertFalse(_is_ignored(path), f"{path} should be tracked (gitignore negation)")

    def test_only_allowlisted_memory_files_are_tracked(self):
        out = subprocess.run(
            ["git", "ls-files", "-z", "--", MEMORY_DIR],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8")
        tracked = {f for f in out.split("\0") if f}
        rel = {Path(f).relative_to(MEMORY_DIR).as_posix() for f in tracked}
        self.assertEqual(rel, TRACKED_ALLOWLIST)


if __name__ == "__main__":
    unittest.main()
