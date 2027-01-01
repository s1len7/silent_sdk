"""허브 업데이트/재시작 회귀 테스트.

실기에서 "업데이트/재시작을 눌렀더니 재시작이 안 된다"는 제보의 원인을 고정한다.

1. 트레이 Job Object에 BREAKAWAY_OK가 없어 `/api/update` 재시작 도우미가
   CREATE_BREAKAWAY_FROM_JOB에 실패하고, Job 안에서 실행되다가 트레이 종료
   (`KILL_ON_JOB_CLOSE`)와 함께 죽어 새 트레이가 뜨지 않던 문제.
2. 트레이 메뉴의 재시작이 "2초 뒤 Start-ScheduledTask"라서 이전 인스턴스가
   아직 Running(또는 싱글톤 락 보유)일 때 `MultipleInstances=IgnoreNew`로
   무시되어 트레이가 영영 돌아오지 않던 경합.
3. 종료 플래그가 `tools/silent-hub/tmp/`에 생겨 저장소 `tmp/` 규칙 밖이던 문제.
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
RESTART_SCRIPT = HERE / "restart-hub.ps1"
MONITOR_SERVER = HERE / "monitor-server.py"


def _read(path):
    return path.read_text(encoding="utf-8-sig")


class HubRestartTest(unittest.TestCase):
    def test_tray_job_allows_breakaway_for_update_helper(self):
        text = _read(TRAY_SCRIPT)
        self.assertIn("JOB_OBJECT_LIMIT_BREAKAWAY_OK = 0x00000800", text)
        lines = [ln for ln in text.splitlines() if "info.Basic.LimitFlags" in ln]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE", lines[0])
        self.assertIn("JOB_OBJECT_LIMIT_BREAKAWAY_OK", lines[0])

    def test_monitor_update_spawns_restart_hub_with_breakaway(self):
        text = _read(MONITOR_SERVER)
        start = text.index('if parsed.path == "/api/update":')
        end = text.index('if parsed.path == "/api/settings":', start)
        branch = text[start:end]
        self.assertIn("core.RESTART_HUB_PS1", branch)
        self.assertIn('"-File"', branch)
        self.assertIn("0x01000000", branch)  # CREATE_BREAKAWAY_FROM_JOB
        self.assertIn("except OSError:", branch)
        self.assertNotIn("tray-status.ps1*", branch)

    def test_tray_relaunch_uses_restart_hub_instead_of_fixed_sleep(self):
        text = _read(TRAY_SCRIPT)
        self.assertNotIn("Start-Sleep -Seconds 2; if (Get-ScheduledTask", text)
        self.assertIn("function Invoke-HubRelaunch", text)
        self.assertGreaterEqual(text.count("Invoke-HubRelaunch"), 3)
        self.assertIn("Join-Path $coreDir 'restart-hub.ps1'", text)

    def test_restart_hub_waits_for_previous_instance_before_starting(self):
        text = _read(RESTART_SCRIPT)
        # 이전 인스턴스가 Running이면 IgnoreNew 정책 때문에 시작 요청이 무시된다.
        self.assertIn("function Test-TrayRunning", text)
        self.assertIn("State -eq 'Running'", text)
        wait_idx = text.index("for ($i = 0; $i -lt 80; $i++)")
        run_idx = text.index("schtasks /run /tn $taskName")
        self.assertLess(wait_idx, run_idx)
        # 예약 작업이 없으면 직접 실행으로 폴백한다.
        self.assertIn("platform-windows\\tray-status.ps1", text)
        # 모니터 응답 확인은 시간 상한이 있다.
        self.assertIn("AddSeconds(45)", text)

    def test_restart_hub_force_stops_tray_that_ignores_exit_flag(self):
        text = _read(RESTART_SCRIPT)
        self.assertIn("Stop-Process -Id $_.ProcessId -Force", text)
        self.assertIn("*tray-status.ps1*", text)

    def test_exit_flag_lives_in_repo_tmp_for_all_scripts(self):
        flag_line = "Join-Path $repoRoot 'tmp\\tray-exit.flag'"
        tray = _read(TRAY_SCRIPT)
        self.assertIn(flag_line, tray)
        self.assertNotIn("Join-Path $coreDir 'tmp\\tray-exit.flag'", tray)
        hub = _read(RESTART_SCRIPT)
        self.assertIn(flag_line, hub)
        self.assertIn("$repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)", hub)

    def test_restart_hub_constant_points_to_existing_script(self):
        self.assertEqual(Path(core.RESTART_HUB_PS1), RESTART_SCRIPT)
        self.assertTrue(RESTART_SCRIPT.is_file())


if __name__ == "__main__":
    unittest.main()
