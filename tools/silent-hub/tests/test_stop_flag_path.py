"""감독 모듈 정지 플래그 경로 회귀 테스트.

core_service._stopped_flag(Python)와 tray-status.ps1(PowerShell)이 같은
저장소 tmp/stopped-<name>.flag 경로를 봐야 모니터 페이지에서 중지한 모듈을
트레이가 다음 폴링에 되살리지 않는다.
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402

REPO_ROOT = HERE.parents[1]
TRAY_SCRIPT = HERE / "platform-windows" / "tray-status.ps1"


class StopFlagPathTest(unittest.TestCase):
    def test_python_stop_flag_uses_repo_tmp(self):
        flag = core._stopped_flag({"name": "agent bridge/x"})
        self.assertEqual(flag.parent, REPO_ROOT / "tmp")
        self.assertEqual(flag.name, "stopped-agent_bridge_x.flag")
        self.assertEqual(core._runtime_tmp_dir(), REPO_ROOT / "tmp")

    def test_tray_checks_same_repo_tmp_stop_flag(self):
        text = TRAY_SCRIPT.read_text(encoding="utf-8-sig")
        lines = [ln.strip() for ln in text.splitlines()
                 if "stopped-" in ln and "Join-Path" in ln]
        self.assertEqual(len(lines), 1, lines)
        line = lines[0]
        self.assertIn('Join-Path $repoRoot ("tmp\\stopped-"', line)
        self.assertNotIn("$scriptDir", line)
        # $repoRoot가 저장소 루트(core._runtime_tmp_dir()의 부모 두 단계)인지 확인
        self.assertIn("$repoRoot = Split-Path -Parent (Split-Path -Parent $coreDir)", text)


if __name__ == "__main__":
    unittest.main()
