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

    def test_tray_relaunch_breaks_away_from_child_job(self):
        # 메뉴 재시작 도우미가 트레이 Child Job Object 안에 남면 KILL_ON_JOB_CLOSE가
        # 트레이 종료와 함께 도우미를 죽여 "꺼지고 안 켜지는" 증상이 난다.
        tray = _read(TRAY_SCRIPT)
        self.assertIn("function Invoke-HubRelaunchProcess", tray)
        self.assertIn("if (-not ('SilentHub.Breakaway' -as [type]))", tray)
        self.assertEqual(tray.count("class Breakaway"), 1)
        self.assertIn("CREATE_BREAKAWAY_FROM_JOB (0x01000000) | CREATE_NO_WINDOW (0x08000000)", tray)
        self.assertIn("const uint flags = 0x01000000u | 0x08000000u;", tray)
        self.assertIn("static extern bool CreateProcess(", tray)
        self.assertIn("[SilentHub.Breakaway]::Start($cmdLine, $coreDir)", tray)
        start = tray.index("function Invoke-HubRelaunch {")
        end = tray.index("function Invoke-TraySelfUpdate {", start)
        relaunch = tray[start:end]
        self.assertIn("Invoke-HubRelaunchProcess -Arguments \"-File `\"$helper`\"\"", relaunch)
        self.assertIn("Invoke-HubRelaunchProcess -Arguments \"-Command `\"$relaunchCmd`\"\"", relaunch)
        # 분리 실행이 우선이고 예전 Start-Process conhost는 실패 시 폴백으로만 남는다.
        self.assertLess(
            relaunch.index("Invoke-HubRelaunchProcess -Arguments"),
            relaunch.index("Start-Process conhost.exe"),
        )
        # 분리 실행 실패는 조용히 넘어가지 않고 tray-events.log에 남긴다.
        self.assertIn("tmp\\logs\\tray-events.log", tray)
        self.assertIn("'relaunch-breakaway-failed' @{ win32 = $errCode }", tray)
        self.assertIn("'relaunch-breakaway-error' @{ error = $_.Exception.Message }", tray)

    def test_restart_hub_narrows_tray_process_match(self):
        hub = _read(RESTART_SCRIPT)
        pattern = "$_.Name -match '^(powershell|pwsh)(\\.exe)?$' -and $_.CommandLine -like '*tray-status.ps1*'"
        self.assertIn(pattern, hub)
        self.assertGreaterEqual(hub.count(pattern), 2)
        self.assertNotIn("Where-Object { $_.CommandLine -like '*tray-status.ps1*' }", hub)

    def test_restart_hub_removes_flag_only_after_tray_exited(self):
        hub = _read(RESTART_SCRIPT)
        self.assertEqual(hub.count("Remove-Item $flag"), 1)
        wait_idx = hub.index("for ($i = 0; $i -lt 80; $i++)")
        wait_end = hub.index("\n}\n", wait_idx)
        remove_idx = hub.index("Remove-Item $flag")
        self.assertGreater(remove_idx, wait_end)

    def test_restart_hub_constant_points_to_existing_script(self):
        self.assertEqual(Path(core.RESTART_HUB_PS1), RESTART_SCRIPT)
        self.assertTrue(RESTART_SCRIPT.is_file())


if __name__ == "__main__":
    unittest.main()
