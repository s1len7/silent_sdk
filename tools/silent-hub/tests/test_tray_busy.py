"""트레이 공용 busy 헬퍼(`tray-busy-lib.ps1`) 회귀 테스트(이슈 #209 Batch 0).

PR #213이 만든 레이아웃 바로잡기 패턴(Start-Job + 100ms WinForms Timer,
메뉴·툴팁 Braille 스피너, busy 아이콘, 3초 지연 풍선, watchdog, 단일 완료 경로와
`finally` 복원, `*_ms` logfmt)을 일반화한 공용 `tray-busy-lib.ps1`이 올바른
계약을 갖는지 Windows 실기 없이 정적으로 검증한다.

- `tray-status.ps1`은 새 라이브러리를 dot-source 한 줄만 추가한다
  (레이아웃 바로잡기 `Invoke-LayoutFix*`·`layout-fix-lib.ps1`은 건드리지 않는다).
- 스피너 문자 집합은 TUI `SPINNER_FRAMES` 정본과 같고, 3000ms/70000ms/100ms
  상수를 쓰며, 중복 실행은 skip 로그로 남긴다.
- 라이브러리 dot-source는 함수·기본값만 정의하고(Add-Type·UI·프로세스 없음)
  UTF-8 BOM과 CRLF를 유지한다.
"""
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tui_style  # noqa: E402

PLATFORM = HERE / "platform-windows"
TRAY = PLATFORM / "tray-status.ps1"
LIB = PLATFORM / "tray-busy-lib.ps1"
LAYOUT_LIB = PLATFORM / "layout-fix-lib.ps1"


def _read(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return fh.read()


TEXT = _read(TRAY)
LIB_TEXT = _read(LIB)


def _body(text, name):
    # 열 0의 `}` 다음이 빈 줄·다음 함수·EOF일 때만 함수 끝으로 본다.
    m = re.search(
        rf"function {re.escape(name)} \{{\r?\n(.*?)\r?\n\}}(?=\r?\n\r?\n|\r?\nfunction |\r?\n?\Z)",
        text,
        re.S,
    )
    if m is None:
        raise AssertionError(f"function {name} not found")
    return m.group(1)


def _strip_functions(text):
    return re.sub(
        r"function [A-Za-z0-9-]+ \{\r?\n.*?\r?\n\}\r?\n(?=\r?\n|function |\Z)",
        "",
        text,
        flags=re.S,
    )


class TrayBusyWiringTest(unittest.TestCase):
    def test_tray_dot_sources_busy_lib_once_after_layout_lib(self):
        line = ". (Join-Path $scriptDir 'tray-busy-lib.ps1')"
        self.assertEqual(TEXT.count(line), 1)
        layout_idx = TEXT.index(". (Join-Path $scriptDir 'layout-fix-lib.ps1')")
        busy_idx = TEXT.index(line)
        self.assertLess(layout_idx, busy_idx)
        # 레이아웃 라이브러리와 진입점은 그대로 남는다(PR #213 불변).
        self.assertIn("function Invoke-LayoutFix {", TEXT)
        self.assertIn("function Invoke-LayoutFixTick {", TEXT)

    def test_layout_fix_spinner_matches_tui_and_busy_lib(self):
        layout_m = re.search(r"\$script:layoutFixSpinnerFrames = '([^']+)'", TEXT)
        self.assertIsNotNone(layout_m)
        self.assertEqual(layout_m.group(1), tui_style.SPINNER_FRAMES)
        self.assertIn(f"$script:trayBusySpinnerFrames = '{tui_style.SPINNER_FRAMES}'", LIB_TEXT)


class TrayBusyLibContractTest(unittest.TestCase):
    def test_lib_defines_expected_functions(self):
        for name in (
            "Get-TrayBusyIcon",
            "Format-TrayBusyText",
            "Set-TrayBusyMenuItem",
            "Clear-TrayBusyTimer",
            "Write-TrayBusyEvent",
            "Invoke-TrayBusyFinish",
            "Invoke-TrayBusyTick",
            "Invoke-TrayBusyAction",
        ):
            self.assertIn(f"function {name} {{", LIB_TEXT, name)

    def test_lib_dot_source_has_only_defaults_and_functions(self):
        leftover = _strip_functions(LIB_TEXT)
        code_lines = [
            ln.strip() for ln in leftover.splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        self.assertEqual(len(code_lines), 5, code_lines)
        for line in code_lines:
            self.assertRegex(line, r"^\$script:trayBusy[A-Za-z]* = ")
        # Add-Type 컴파일·창/프로세스 실행·풍선 API 직접 호출 없음.
        code_only = "\n".join(
            ln for ln in LIB_TEXT.splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")
        )
        for forbidden in ("Add-Type", "Start-Process", "ShowBalloonTip", "MessageBox", "conhost"):
            self.assertNotIn(forbidden, code_only, forbidden)

    def test_constants_match_pr213_timing_contract(self):
        self.assertIn("$script:trayBusyPollMs = 100", LIB_TEXT)
        self.assertIn("$script:trayBusySlowNoticeMs = 3000", LIB_TEXT)
        self.assertIn("$script:trayBusyWatchdogMs = 70000", LIB_TEXT)
        self.assertIn("$script:trayBusy = $null", LIB_TEXT)

    def test_busy_icon_reuses_dot_icon_singleton(self):
        body = _body(LIB_TEXT, "Get-TrayBusyIcon")
        self.assertIn("Get-DotIcon", body)
        self.assertIn("[System.Drawing.Color]::DeepSkyBlue", body)
        self.assertIn("[System.Drawing.Color]::White", body)

    def test_format_text_uses_spinner_frames(self):
        body = _body(LIB_TEXT, "Format-TrayBusyText")
        self.assertIn("param([string]$Label, [int]$Frame = 0)", body)
        self.assertIn("$frames = $script:trayBusySpinnerFrames", body)
        self.assertIn("$spin = $frames[$Frame % $frames.Length]", body)
        self.assertIn('return "$spin $Label"', body)

    def test_menu_item_helper_has_should_process_suppression(self):
        body = _body(LIB_TEXT, "Set-TrayBusyMenuItem")
        self.assertIn("SuppressMessageAttribute('PSUseShouldProcessForStateChangingFunctions'", body)
        self.assertIn("$target.IsDisposed", body)
        self.assertIn("$target.Text = $Text", body)
        self.assertIn("$target.Enabled = $Enabled", body)

    def test_start_job_timer_and_immediate_feedback(self):
        body = _body(LIB_TEXT, "Invoke-TrayBusyAction")
        self.assertIn("[Parameter(Mandatory = $true)][string]$Key", body)
        self.assertIn("[Parameter(Mandatory = $true)][string]$Label", body)
        self.assertIn("[Parameter(Mandatory = $true)][scriptblock]$Action", body)
        self.assertIn("Start-Job -ScriptBlock $Action -ArgumentList $ActionArgs", body)
        self.assertIn("$state.Started = [System.Diagnostics.Stopwatch]::StartNew()", body)
        self.assertIn("$icon.Icon = Get-TrayBusyIcon", body)
        self.assertIn("Set-TrayBusyMenuItem -Text $spinText -Enabled $false -Item $MenuItem", body)
        self.assertIn("Show-TrayBusyTip", body)
        self.assertIn("New-Object System.Windows.Forms.Timer", body)
        self.assertIn("$busyTimer.Interval = $PollMs", body)
        self.assertIn("$busyTimer.Add_Tick({ Invoke-TrayBusyTick })", body)
        self.assertIn("$busyTimer.Start()", body)
        # 시작 풍선 없음: 3초 지연 알림은 tick이 맡는다.
        self.assertNotIn("Show-TrayNotice", body)
        # 타이머가 0이면 상수 기본값으로 채운다.
        self.assertIn("if ($WatchdogMs -le 0) { $WatchdogMs = $script:trayBusyWatchdogMs }", body)
        self.assertIn("if ($SlowNoticeMs -le 0) { $SlowNoticeMs = $script:trayBusySlowNoticeMs }", body)
        self.assertIn("if ($PollMs -le 0) { $PollMs = $script:trayBusyPollMs }", body)

    def test_duplicate_action_is_skipped_and_logged_before_start_job(self):
        body = _body(LIB_TEXT, "Invoke-TrayBusyAction")
        guard = body.index("if ($null -ne $script:trayBusy) {")
        start = body.index("Start-Job -ScriptBlock $Action")
        self.assertLess(guard, start)
        branch = body[guard:start]
        self.assertIn('-EventName "$Key-skip"', branch)
        self.assertIn("reason = 'already-running'", branch)
        self.assertIn("return $false", branch)

    def test_tick_handles_exit_watchdog_slow_notice_and_spinner(self):
        tick = _body(LIB_TEXT, "Invoke-TrayBusyTick")
        self.assertIn("$job.State -notin @('Running', 'NotStarted')", tick)
        self.assertIn("Invoke-TrayBusyFinish -TimedOut $false", tick)
        self.assertIn("if ($totalMs -ge $state.WatchdogMs) {", tick)
        self.assertIn("Invoke-TrayBusyFinish -TimedOut $true", tick)
        slow_idx = tick.index("$state.SlowNoticeShown")
        notice_idx = tick.index("Show-TrayNotice -Text $slowText -TipIcon 'Info'")
        self.assertLess(slow_idx, notice_idx)
        self.assertIn("$totalMs -ge $state.SlowNoticeMs", tick)
        self.assertIn("$state.Frame++", tick)
        self.assertIn("Format-TrayBusyText -Label $state.Label -Frame $state.Frame", tick)
        self.assertIn("Set-TrayBusyMenuItem -Text $spinText -Enabled $false -Item $state.MenuItem", tick)
        self.assertIn('$tipText = "$script:appName · $spinText"', tick)
        self.assertIn("if ($tipText.Length -gt 63) { $tipText = $tipText.Substring(0, 63) }", tick)
        self.assertIn("if ($icon.Text -ne $tipText) { $icon.Text = $tipText }", tick)
        # tick 자체는 시작 풍선을 띄우지 않는다(3초 지연 1회만).
        self.assertEqual(tick.count("Show-TrayNotice"), 1)

    def test_finish_is_single_path_with_finally_restore_and_metrics(self):
        fin = _body(LIB_TEXT, "Invoke-TrayBusyFinish")
        self.assertIn("param([bool]$TimedOut = $false)", fin)
        self.assertIn("Stop-Job -Job $job -ErrorAction SilentlyContinue", fin)
        self.assertIn("$result = Receive-Job -Job $job -ErrorAction Stop", fin)
        self.assertIn("$totalMs = if ($null -ne $state.Started)", fin)
        self.assertIn('-EventName "$($state.Key)-done" -Fields $doneFields', fin)
        for field in ("total_ms = $totalMs", "exit_code = $exitCode", "timed_out = "):
            self.assertIn(field, fin)
        self.assertIn('$doneFields["$($metric)_ms"] = $totalMs', fin)
        self.assertIn("Write-LogConsole 'silent-hub'", fin)
        # 풍선은 타임아웃·실패(OnComplete 없음)만.
        self.assertIn("if ($TimedOut) {", fin)
        self.assertIn("Show-TrayNotice -Text \"$($state.Label) 응답이 없어 중단했습니다", fin)
        self.assertIn("} elseif (-not $ok -and $null -eq $state.OnComplete) {", fin)
        self.assertIn("Show-TrayNotice -Text \"$($state.Label) 실패: $jobError\" -TipIcon 'Warning'", fin)
        self.assertIn("& $state.OnComplete $ctx", fin)
        self.assertIn("} finally {", fin)
        finally_part = fin[fin.index("} finally {") :]
        self.assertIn("Clear-TrayBusyTimer", finally_part)
        self.assertIn("$item.Text = $state.MenuItemText", finally_part)
        self.assertIn("$item.Enabled = $state.MenuItemEnabled", finally_part)
        self.assertIn("Remove-Job -Job $job -Force", finally_part)
        self.assertIn("$script:trayBusy = $null", finally_part)
        self.assertIn("Sync-TrayIcon", finally_part)

    def test_ps1_bom_crlf_and_layout_files_untouched(self):
        for path in (LIB, TRAY):
            raw = path.read_bytes()
            self.assertEqual(raw[:3], b"\xef\xbb\xbf", path.name)
            text = raw[3:].decode("utf-8")
            self.assertEqual(text.count("\r\n"), text.count("\n"), path.name)
        # 레이아웃 라이브러리는 이번 변경과 무관하게 그대로다.
        self.assertTrue(LAYOUT_LIB.is_file())
        layout_lib = _read(LAYOUT_LIB)
        self.assertIn("function Sync-LayoutFixWindow {", layout_lib)


if __name__ == "__main__":
    unittest.main()
