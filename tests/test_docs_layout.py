"""Layout regression tests for the `.agents/` (standard) / `.silent/` (repo settings) / `docs/` (human docs) split."""

import importlib.util
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THIS_FILE = Path(__file__).resolve().relative_to(ROOT).as_posix()

# Non-standard .agents/ paths that moved under docs/ (architecture -> docs/architecture, guides -> docs/guides)
# and then under .silent/ (rules/agents/output-styles/skills-lock.json -> .silent/), plus the retired commands
# directory that must stay consolidated into `.agents/skills/`. `.agents/README.md` stays in place as the .agents/
# entry point and `docs/agent/` keeps only its human-readable README.
STALE_AGENT_PREFIXES = (
    ".agents/architecture",
    ".agents/guides",
    ".agents/rules",
    ".agents/agents",
    ".agents/commands",
    ".agents/output-styles",
    ".agents/skills-lock.json",
    "docs/agent/commands",
    "docs/agent/rules",
    "docs/agent/agents",
    "docs/agent/output-styles",
    "docs/agent/skills-lock.json",
)

# Every former slash command in docs/agent/commands/ maps to a skill of the same name (alias skills keep the
# exact `/command` trigger), and aliases also keep their trigger in the canonical skill's description.
COMMAND_SKILL_MAP = {
    "18": "prevent",
    "agent-status": "agent-status",
    "audit-docs": "audit-docs",
    "audit-readme": "audit-readme",
    "audit-rules": "audit-rules",
    "audit-secrets": "audit-secrets",
    "audit-telemetry": "audit-telemetry",
    "briefing": "briefing",
    "ci": "ci-debug",
    "commit": "git-commit-push",
    "delegate-prompt": "team-delegation",
    "device-status": "device-status",
    "diff-html": "diff-html",
    "fix-issue": "fix-issue",
    "gh": "github-control",
    "git-sync": "git-sync",
    "init-dir": "init-dir",
    "new-skill": "skill-creator",
    "open-work": "open-work",
    "pend": "pending-commits",
    "pending-commits": "pending-commits",
    "prevent": "prevent",
    "qa": "verification",
    "quota-check": "free-model-check",
    "resolve-conflict": "git-sync",
    "signup-service": "signup-service",
    "summon": "summon",
    "todo": "todo",
}


def _gen_llms_txt_module():
    path = ROOT / "tools" / "gen-llms-txt" / "gen_llms_txt.py"
    spec = importlib.util.spec_from_file_location("gen_llms_txt_for_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _skill_description(skill_md: Path) -> str:
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    match = re.match(r"^---\n(.*?)\n---", text, re.S)
    if not match:
        return ""
    for line in match.group(1).splitlines():
        if line.startswith("description:"):
            value = line.split(":", 1)[1].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            return value
    return ""


class DocsLayoutTest(unittest.TestCase):
    def test_llms_txt_indexes_agent_docs(self):
        text = _gen_llms_txt_module().build()
        for expected in (
            "- [agents/muse](.silent/rules/agents/muse.md):",
            "- [agents/pickle](.silent/rules/agents/pickle.md):",
            "## Rules (`.silent/rules/`)",
            "## Skills (`.agents/skills/`)",
            "## Architecture (`docs/architecture/`)",
            "## Guides (`docs/guides/`)",
            "- [org-chart](docs/architecture/org-chart.md):",
            "- [muse/operating-procedure](docs/architecture/muse/operating-procedure.md):",
            "- [design-patterns](docs/guides/design-patterns.md):",
            "- [docs/agent/README.md](docs/agent/README.md):",
            "## Agent config (`.silent/agents/`, `.silent/output-styles/`, `.silent/memory/`)",
            "- [agents/docs-reviewer](.silent/agents/docs-reviewer.md):",
            "- [output-styles/silent-report](.silent/output-styles/silent-report.md):",
            "- [memory/SHARED](.silent/memory/SHARED.md):",
            "- [git-sync](.agents/skills/git-sync/SKILL.md):",
            "- [prevent](.agents/skills/prevent/SKILL.md):",
        ):
            self.assertIn(expected, text)
        self.assertNotIn("docs/agent/commands", text)

    def test_agents_dir_only_holds_standard_entries(self):
        entries = sorted(p.name for p in (ROOT / ".agents").iterdir())
        self.assertEqual(entries, ["AGENTS.md", "README.md", "skills"])

    def test_moved_agent_doc_dirs_have_readme(self):
        for rel in (
            ".agents/README.md",
            ".silent/README.md",
            "docs/agent/README.md",
            ".silent/rules/README.md",
            ".silent/agents/README.md",
            ".silent/output-styles/README.md",
            "docs/architecture/README.md",
            "docs/guides/README.md",
        ):
            self.assertTrue((ROOT / rel).is_file(), rel)

    def test_docs_index_readmes_list_every_doc_and_subfolder(self):
        index_dirs = (
            "docs",
            "docs/architecture",
            "docs/guides",
            "docs/agent",
            ".silent",
            ".silent/rules",
            ".silent/rules/agents",
            ".silent/agents",
            ".silent/output-styles",
        )
        for rel in index_dirs:
            folder = ROOT / rel
            text = (folder / "README.md").read_text(encoding="utf-8", errors="replace")
            for entry in sorted(folder.iterdir()):
                if entry.name == "README.md":
                    continue
                if entry.is_dir() or entry.suffix == ".md":
                    self.assertIn(entry.name, text, f"{rel}/README.md does not index {entry.name}")

    def test_github_index_lists_every_workflow(self):
        index = (ROOT / ".github" / "INDEX.md").read_text(encoding="utf-8", errors="replace")
        for workflow in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
            self.assertIn(workflow.stem, index, f".github/INDEX.md does not list {workflow.name}")

    def test_commands_directory_is_gone(self):
        self.assertFalse((ROOT / "docs" / "agent" / "commands").exists())
        listed = subprocess.run(
            ["git", "ls-files", "--", "docs/agent/commands"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8", errors="replace").strip()
        self.assertEqual(listed, "")

    def test_all_28_commands_are_discoverable_as_skills(self):
        self.assertEqual(len(COMMAND_SKILL_MAP), 28)
        readme = (ROOT / ".agents" / "skills" / "README.md").read_text(encoding="utf-8", errors="replace")
        for command, canonical in COMMAND_SKILL_MAP.items():
            own = ROOT / ".agents" / "skills" / command / "SKILL.md"
            self.assertTrue(own.is_file(), f"missing skill for /{command}")
            self.assertIn(f"/{command}", _skill_description(own), f"/{command} trigger missing in {own}")
            self.assertIn(f"| [{command}]({command}/SKILL.md) |", readme)
            target = ROOT / ".agents" / "skills" / canonical / "SKILL.md"
            self.assertTrue(target.is_file(), f"missing canonical skill {canonical} for /{command}")
            self.assertIn(
                f"/{command}",
                _skill_description(target),
                f"/{command} trigger missing in {canonical} description",
            )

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

    def test_no_stale_split_docs_agent_path_components(self):
        # Catch pathlib-style joins like `"docs" / "agent" / "rules"` that plain string scanning misses.
        listed = subprocess.run(
            ["git", "ls-files", "-z", "--", "*.py", "*.sh", "*.ps1"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8", errors="replace")
        pattern = re.compile(r"""["']docs["']\s*[/,+]\s*["']agent["']""")
        hits = []
        for rel in listed.split("\0"):
            if not rel or rel == THIS_FILE:
                continue
            path = ROOT / rel
            if not path.is_file():
                continue
            text = path.read_bytes().decode("utf-8", errors="ignore")
            if pattern.search(text):
                hits.append(rel)
        self.assertEqual([], hits)


if __name__ == "__main__":
    unittest.main()
