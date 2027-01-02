"""Regression tests for `.githooks/check-private-files.sh` (`USER.md` public root vs private subfolders)."""

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / ".githooks" / "check-private-files.sh"


def _run_guard(paths: tuple[str, ...]) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        subprocess.run(["git", "init", "-q"], cwd=work, check=True)
        for rel in paths:
            target = work / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("placeholder\n", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=work, check=True)
        result = subprocess.run(
            ["sh", str(GUARD), "--all"],
            cwd=work,
            capture_output=True,
            text=True,
        )
        return result.returncode, result.stdout + result.stderr


class PrivateFilesGuardTest(unittest.TestCase):
    def test_root_public_user_md_is_allowed(self):
        code, output = _run_guard(("USER.md",))
        self.assertEqual(0, code, output)

    def test_subfolder_user_md_is_blocked(self):
        code, output = _run_guard(("devices/muse/USER.md",))
        self.assertNotEqual(0, code)
        self.assertIn("private file blocked: devices/muse/USER.md", output)

    def test_memory_md_is_blocked_everywhere(self):
        code, output = _run_guard(("MEMORY.md", "docs/MEMORY.md"))
        self.assertNotEqual(0, code)
        self.assertIn("private file blocked: MEMORY.md", output)
        self.assertIn("private file blocked: docs/MEMORY.md", output)


if __name__ == "__main__":
    unittest.main()
