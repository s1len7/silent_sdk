"""Layout regression tests for the docs/ (humans) vs .agents/ (agents) document split."""

import importlib.util
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THIS_FILE = Path(__file__).resolve().relative_to(ROOT).as_posix()

# Paths that belonged to documents moved from docs/ into .agents/.
MOVED_DOC_PREFIXES = tuple(
    "docs/" + p
    for p in (
        "architecture/",
        "muse/",
        "guides/agent-commands-cheatsheet.md",
        "guides/agent-report-template.md",
        "guides/design-patterns.md",
        "guides/visual-cheatsheet.md",
        "guides/images/",
    )
)


def _gen_llms_txt_module():
    path = ROOT / "tools" / "gen-llms-txt" / "gen_llms_txt.py"
    spec = importlib.util.spec_from_file_location("gen_llms_txt_for_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DocsLayoutTest(unittest.TestCase):
    def test_llms_txt_indexes_agent_docs(self):
        text = _gen_llms_txt_module().build()
        for expected in (
            "- [agents/muse](.agents/rules/agents/muse.md):",
            "- [agents/pickle](.agents/rules/agents/pickle.md):",
            "## Architecture (`.agents/architecture/`)",
            "## Guides (`.agents/guides/`)",
            "- [org-chart](.agents/architecture/org-chart.md):",
            "- [muse/operating-procedure](.agents/architecture/muse/operating-procedure.md):",
            "- [design-patterns](.agents/guides/design-patterns.md):",
        ):
            self.assertIn(expected, text)

    def test_no_stale_docs_references(self):
        listed = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8", errors="replace")
        hits = []
        for rel in listed.split("\0"):
            if not rel or rel == THIS_FILE or "/upstream/" in rel:
                continue
            path = ROOT / rel
            if not path.is_file():
                continue
            text = path.read_bytes().decode("utf-8", errors="ignore")
            for prefix in MOVED_DOC_PREFIXES:
                if prefix in text:
                    hits.append(f"{rel}: {prefix}")
        self.assertEqual([], hits)


if __name__ == "__main__":
    unittest.main()
