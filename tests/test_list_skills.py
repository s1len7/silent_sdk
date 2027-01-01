"""tools/list-skills/list_skills.py 동작 회귀 테스트."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "list-skills" / "list_skills.py"


def run_script(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


class ListSkillsTest(unittest.TestCase):
    def test_json_groups_cover_all_skills_and_lock_flags(self):
        result = run_script("--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        expected = sorted(p.parent.name for p in (ROOT / ".agents" / "skills").glob("*/SKILL.md"))
        listed = sorted(
            entry["name"] for items in data["groups"].values() for entry in items
        )
        self.assertEqual(listed, expected)
        self.assertEqual(data["total"], len(expected))
        for origin, items in data["groups"].items():
            self.assertIn(origin, ("external", "adapted", "custom"))
            for entry in items:
                self.assertEqual(entry["origin"], origin)
                self.assertTrue(entry["description"])
                if origin in ("external", "adapted"):
                    self.assertTrue(entry["lock_registered"], entry["name"])
                else:
                    self.assertFalse(entry["lock_registered"], entry["name"])

    def test_origin_filter_only_returns_requested_group(self):
        result = run_script("--format", "json", "--origin", "adapted")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(list(data["groups"]), ["adapted"])
        self.assertTrue(all(e["origin"] == "adapted" for e in data["groups"]["adapted"]))

    def test_markdown_lists_every_skill(self):
        result = run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        for path in sorted((ROOT / ".agents" / "skills").glob("*/SKILL.md")):
            name = path.parent.name
            self.assertIn(f"| [{name}]({name}/SKILL.md) |", result.stdout)

    def test_markdown_has_official_site_column(self):
        result = run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("| 이름 | 설명 | 공식 사이트 | 출처/라이선스 |", result.stdout)
        self.assertIn("[aihero.dev/skills](https://www.aihero.dev/skills)", result.stdout)
        self.assertIn("— (GitHub가 공식)", result.stdout)
        self.assertIn("라이선스 미기재 (소스 저장소 기준)", result.stdout)

    def test_readme_is_up_to_date(self):
        result = run_script("--check")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
