"""회귀 방지: 옛 제어 도구 폴더·스킬·워커·도구 이름이 새 이름으로 바뀌었는지 검사한다.

추적 중인 파일만 대상으로 하므로 개인 백업·임시 스크래치 사본은 제외한다.
커밋 히스토리는 대상이 아니다(과거 이름은 기록으로만 남는다).
"""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OLD_TOKENS = [
    "control-" + "pickle-ui",
    "control_" + "pickle_ui.ps1",
    "pickle_" + "status",
    "pickle_" + "read",
    "pickle_" + "send",
    "pickle-" + "ui MCP",
]


def _tracked_files() -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    if result.returncode == 0:
        return [ROOT / part for part in result.stdout.decode("utf-8", "replace").split("\0") if part]
    skipped = {".git", "__pycache__", ".venv", "tmp", "node_modules", ".pytest_cache"}
    return [
        path
        for path in ROOT.rglob("*")
        if path.is_file() and not skipped & set(path.relative_to(ROOT).parts)
    ]


class LegacyNameTests(unittest.TestCase):
    def test_no_legacy_tool_names(self) -> None:
        hits: list[str] = []
        for path in _tracked_files():
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if "\x00" in text:
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                for token in OLD_TOKENS:
                    if token in line:
                        hits.append(f"{path.relative_to(ROOT)}:{lineno}: {token}")
        self.assertEqual(hits, [], "옛 이름 참조가 남아 있습니다:\n" + "\n".join(hits))

    def test_new_skill_and_readme_exist(self) -> None:
        skill = ROOT / ".agents/skills/control-chat-ui/SKILL.md"
        readme = ROOT / ".agents/skills/README.md"
        self.assertTrue(skill.is_file(), "새 스킬 파일이 없습니다")
        self.assertTrue(readme.is_file(), "스킬 목록 README가 없습니다")
        self.assertIn("name: control-chat-ui", skill.read_text(encoding="utf-8"))
        self.assertIn("| [control-chat-ui](control-chat-ui/SKILL.md) |", readme.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()