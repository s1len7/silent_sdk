"""Regression guard for the per-directory README.md principle.

Every tracked directory in the repository must have a README.md, except the
documented exclusions below. The pre-commit hook only checks newly added
directories; this test protects existing ones from losing their README again
(like `.agents/README.md` did during the docs/agent migration).
"""

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Excluded subtrees (prefix match on the directory path with trailing slash):
# - `.agents/skills/`: skill folders use SKILL.md (agentskills.io standard) and
#   their scripts/, references/, assets/, steps/, upstream/ belong to the skill.
# - `.github/`: GitHub metadata; `.github/INDEX.md` is the folder index.
EXCLUDED_PREFIXES = (
    ".agents/skills/",
    ".github/",
)

# Runtime artifact placeholders: tracked only through .gitkeep/.gitignore.
PLACEHOLDER_FILES = {".gitkeep", ".gitignore"}


def _tracked_files():
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    return [f for f in out.split("\0") if f]


class DirectoryReadmeTest(unittest.TestCase):
    def test_every_tracked_directory_has_readme(self):
        direct = {}
        dirs = set()
        for f in _tracked_files():
            parts = f.split("/")
            for i in range(1, len(parts)):
                dirs.add("/".join(parts[: i]))
            if len(parts) > 1:
                direct.setdefault("/".join(parts[:-1]), set()).add(parts[-1])

        missing = []
        for d in sorted(dirs):
            rel = d + "/"
            if any(rel.startswith(prefix) for prefix in EXCLUDED_PREFIXES):
                continue
            # Vendored upstream snapshots stay unmodified.
            if rel.endswith("/upstream/") or "/upstream/" in rel:
                continue
            names = direct.get(d, set())
            if "README.md" in names:
                continue
            if names and names <= PLACEHOLDER_FILES:
                continue
            missing.append(d)
        self.assertEqual([], missing, "directories missing README.md")


if __name__ == "__main__":
    unittest.main()
