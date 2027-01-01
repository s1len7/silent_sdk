"""Regression tests: rotated runtime logs (*.log.1, *.log.2, ...) stay gitignored."""

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROTATED_LOG_PATHS = (
    "youtube-ad-skip.log.1",
    "tools/silent-hub/foo.log.3",
    "any.log.12",
    "tools/silent-hub/youtube/youtube-ad-skip.log.2",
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


class RotatedLogGitignoreTests(unittest.TestCase):
    def test_rotated_logs_are_ignored(self):
        for path in ROTATED_LOG_PATHS:
            with self.subTest(path=path):
                self.assertTrue(_is_ignored(path), f"{path} should match *.log.[0-9]*")

    def test_regular_files_are_not_ignored(self):
        self.assertFalse(_is_ignored("tests/README.md"))
        self.assertFalse(_is_ignored("tools/silent-hub/tests/README.md"))


if __name__ == "__main__":
    unittest.main()
