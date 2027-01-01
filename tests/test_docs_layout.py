"""Layout regression tests for the `.agents/` (skills only) vs `docs/` (agent + human docs) split."""

import importlib.util
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THIS_FILE = Path(__file__).resolve().relative_to(ROOT).as_posix()

# Non-standard .agents/ paths that moved under docs/ (architecture -> docs/architecture, guides -> docs/guides,
# rules/commands/agents/output-styles/skills-lock.json/README.md -> docs/agent/).
STALE_AGENT_PREFIXES = (
    ".agents/architecture",
    ".agents/guides",
    ".agents/rules",
    ".agents/agents",
    ".agents/commands",
    ".agents/output-styles",
    ".agents/skills-lock.json",
    ".agents/README.md",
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
            "- [agents/muse](docs/agent/rules/agents/muse.md):",
            "- [agents/pickle](docs/agent/rules/agents/pickle.md):",
            "## Rules (`docs/agent/rules/`)",
            "## Commands (`docs/agent/commands/`)",
            "## Architecture (`docs/architecture/`)",
            "## Guides (`docs/guides/`)",
            "- [org-chart](docs/architecture/org-chart.md):",
            "- [muse/operating-procedure](docs/architecture/muse/operating-procedure.md):",
            "- [design-patterns](docs/guides/design-patterns.md):",
            "- [/git-sync](docs/agent/commands/git-sync.md):",
        ):
            self.assertIn(expected, text)

    def test_agents_dir_only_holds_standard_entries(self):
        entries = sorted(p.name for p in (ROOT / ".agents").iterdir())
        self.assertEqual(entries, ["AGENTS.md", "skills"])

    def test_moved_agent_doc_dirs_have_readme(self):
        for rel in (
            "docs/agent/README.md",
            "docs/agent/rules/README.md",
            "docs/agent/commands/README.md",
            "docs/agent/agents/README.md",
            "docs/agent/output-styles/README.md",
            "docs/architecture/README.md",
            "docs/guides/README.md",
        ):
            self.assertTrue((ROOT / rel).is_file(), rel)

    def test_no_stale_agent_paths(self):
        listed = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8", errors="replace")
        hits = []
        for rel in listed.split("\0"):
            if not rel or rel == THIS_FILE:
                continue
            path = ROOT / rel
            if not path.is_file():
                continue
            text = path.read_bytes().decode("utf-8", errors="ignore")
            for prefix in STALE_AGENT_PREFIXES:
                if prefix in text:
                    hits.append(f"{rel}: {prefix}")
        self.assertEqual([], hits)


if __name__ == "__main__":
    unittest.main()
