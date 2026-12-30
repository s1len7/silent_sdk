"""Unit tests for the ncdu-style repo-size view in silent-tray tui.py."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tui  # noqa: E402


class TestRepoSizeTui(unittest.TestCase):
    def setUp(self):
        self.tree = (
            1200,
            {
                ".git": (500, {"objects": (500, {})}),
                "tools": (600, {"silent-tray": (600, {"(files)": (600, {})})}),
                "(files)": (100, {}),
            },
        )

    def test_excludes_git_by_default_and_shows_separately(self):
        frame = tui.render_repo_size_frame(
            self.tree,
            rel_parts=(),
            include_git=False,
            repo_name="silent_sdk",
            fmt_fn=lambda n: f"{n}B",
            width=80,
            height=20,
        )
        self.assertIn("700B", frame)
        self.assertIn(".git 500B 별도", frame)
        self.assertIn("tools/", frame)
        self.assertNotIn("▸ .git/", frame)

    def test_includes_git_when_toggled(self):
        frame = tui.render_repo_size_frame(
            self.tree,
            rel_parts=(),
            include_git=True,
            repo_name="silent_sdk",
            fmt_fn=lambda n: f"{n}B",
            width=80,
            height=20,
        )
        self.assertIn("1200B", frame)
        self.assertIn(".git 500B 포함", frame)
        self.assertIn(".git/", frame)

    def test_drilldown_subpath(self):
        frame = tui.render_repo_size_frame(
            self.tree,
            rel_parts=("tools",),
            repo_name="silent_sdk",
            fmt_fn=lambda n: f"{n}B",
            width=80,
            height=20,
        )
        self.assertIn("Path: tools", frame)
        self.assertIn("silent-tray/", frame)


if __name__ == "__main__":
    unittest.main()
