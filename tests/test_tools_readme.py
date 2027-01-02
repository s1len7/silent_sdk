"""Regression tests for `tools/README.md` completeness.

Every tool folder and every `silent-hub` module folder with a README must be
linked from `tools/README.md`, and the naming-convention notes must keep
matching the actual tool names.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
README = TOOLS / "README.md"

DOMAIN_PREFIXES = ("agent-", "ops-", "repo-", "channel-", "log-")


def _tool_dirs():
    return sorted(
        p.name for p in TOOLS.iterdir() if p.is_dir() and (p / "README.md").is_file()
    )


def _silent_hub_module_dirs():
    hub = TOOLS / "silent-hub"
    return sorted(
        p.name
        for p in hub.iterdir()
        if p.is_dir() and p.name != "tests" and (p / "README.md").is_file()
    )



class ToolsReadmeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = README.read_text(encoding="utf-8")
        cls.lines = cls.text.splitlines()

    def test_every_tool_folder_is_linked(self):
        missing = [name for name in _tool_dirs() if f"]({name}/README.md)" not in self.text]
        self.assertEqual([], missing)

    def test_every_silent_hub_module_is_linked(self):
        missing = [
            name
            for name in _silent_hub_module_dirs()
            if f"](silent-hub/{name}/README.md)" not in self.text
        ]
        self.assertEqual([], missing)

    def test_domain_prefix_row_lists_existing_tools(self):
        row = next(line for line in self.lines if line.startswith("| 도메인 접두사"))
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        self.assertEqual(3, len(cells))
        listed = re.findall(r"`([a-z0-9]+(?:-[a-z0-9]+)+)`", cells[2])
        self.assertTrue(listed)
        dirs = set(_tool_dirs())
        self.assertEqual([], [name for name in listed if name not in dirs])
        for name in listed:
            self.assertTrue(name.startswith(DOMAIN_PREFIXES), name)

    def test_reserved_prefixes_have_no_tools(self):
        dirs = set(_tool_dirs())
        for prefix in ("ops-", "log-"):
            self.assertEqual([], sorted(name for name in dirs if name.startswith(prefix)))

    def test_frozen_exceptions_exist(self):
        line = next(line for line in self.lines if line.startswith("- **동결 예외"))
        frozen = set(re.findall(r"`([a-z0-9-]+)`", line))
        self.assertTrue(frozen)
        self.assertEqual(set(), frozen - set(_tool_dirs()))

    def test_prefix_tools_not_frozen_are_documented(self):
        dirs = set(_tool_dirs())
        referenced = set()
        for line in self.lines:
            if line.startswith(("| 도메인 접두사", "- **동결 예외", "| 단발 동작 도구", "| 독립 앱", "| 공용 라이브러리")):
                referenced.update(re.findall(r"`([a-z0-9-]+)`", line))
        self.assertEqual(set(), dirs - referenced)


if __name__ == "__main__":
    unittest.main()
