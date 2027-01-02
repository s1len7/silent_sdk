"""레이아웃 바로잡기(PowerToys Workspaces) 지연 최적화·스피너 UX 회귀 테스트.

트레이 메뉴/전역 단축키 `Invoke-LayoutFix`가 자식 PowerShell·conhost를 띄우지
않고 PowerToys CLI를 직접 비동기 실행하는지, 공용 `layout-fix-lib.ps1`의 가드·
보정 규칙·종료 코드 문구, 100ms 스피너와 70초 감시 타이머, `Sync-TrayIcon`
실행 중 가드, 3초 지연/실패 전용 풍선, logfmt 계측 필드를 Windows 실기 없이
정적으로 검증한다(Windows PowerShell 실기 실행은 미검증).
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
LIB = PLATFORM / "layout-fix-lib.ps1"
SCRIPT = PLATFORM / "layout-fix.ps1"
def _read(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return fh.read()


TEXT = _read(TRAY)
LIB_TEXT = _read(LIB)
SCRIPT_TEXT = _read(SCRIPT)


def _body(text, name):
    # 열 0의 `}` 다음이 빈 줄·다음 함수·EOF일 때만 함수 끝으로 본다(here-string 안의 `}` 제외).
    m = re.search(
        rf"function {re.escape(name)} \{{\r?\n(.*?)\r?\n\}}(?=\r?\n\r?\n|\r?\nfunction |\r?\n?\Z)",
        text,
        re.S,
    )
    if m is None:
        raise AssertionError(f"function {name} not found")
    return m.group(1)


def _code_only(body):
    """주석·빈 줄을 뺀 코드 줄만 남긴다."""
    return "\n".join(ln for ln in body.splitlines() if ln.strip() and not ln.lstrip().startswith("#"))


def _strip_functions(text):
    """함수 정의(최상위 `function ... {` ~ 열 0의 `}` + 빈 줄/다음 함수/EOF)를 제거한 나머지."""
    return re.sub(
        r"function [A-Za-z0-9-]+ \{\r?\n.*?\r?\n\}\r?\n(?=\r?\n|function |\Z)",
        "",
        text,
        flags=re.S,
    )


class LayoutFixExecutionTest(unittest.TestCase):
    def test_tray_uses_shared_lib_and_spawns_cli_directly(self):
        self.assertIn(". (Join-Path $scriptDir 'layout-fix-lib.ps1')", TEXT)
        body = _body(TEXT, "Invoke-LayoutFix")
        code = _code_only(body).lower()
        # 자식 conhost/PowerShell 스폰 제거: CLI만 직접 비동기로 시작한다.
        self.assertIn("ProcessStartInfo", body)
        self.assertIn("[System.Diagnostics.Process]::Start($psi)", body)
        self.assertNotIn("conhost", code)
        self.assertNotIn("powershell", code)
        self.assertNotIn("layout-fix.ps1", code)
        self.assertNotIn("start-process", code)
        # 창 없이, 셸 없이, 파이프 리다이렉트 없이(교착 방지).
        self.assertIn("$psi.UseShellExecute = $false", body)
        self.assertIn("$psi.CreateNoWindow = $true", body)
        self.assertNotIn("RedirectStandard", body)
        self.assertNotIn("WindowStyle", body)
        # 기존 PowerToys 작업 세트·타임아웃 계약 유지.
        self.assertIn('launch --name', body)
        self.assertIn("--timeout 60", body)
        self.assertIn("Get-LayoutFixCliPath", body)

    def test_winsform_timer_polls_and_watchdog_resets_in_finally(self):
        inv = _body(TEXT, "Invoke-LayoutFix")
        self.assertIn("New-Object System.Windows.Forms.Timer", inv)
        self.assertIn("$layoutTimer.Interval = 100", inv)
        self.assertIn("$layoutTimer.Add_Tick({ Invoke-LayoutFixTick })", inv)
        self.assertNotIn("add_Exited", TEXT)
        tick = _body(TEXT, "Invoke-LayoutFixTick")
        self.assertIn("$proc.HasExited", tick)
        self.assertIn("$script:layoutFixWatchdogMs", tick)
        self.assertIn("Invoke-LayoutFixFinish -ExitCode -1 -TimedOut $true", tick)
        self.assertIn("$script:layoutFixFrame++", tick)
        # 60초 + 여유(10초). 3초 지연 풍선 기준.
        self.assertRegex(TEXT, r"\$script:layoutFixWatchdogMs = 70000")
        self.assertRegex(TEXT, r"\$script:layoutFixSlowNoticeMs = 3000")
        fin = _body(TEXT, "Invoke-LayoutFixFinish")
        self.assertIn("$proc.Kill()", fin)
        self.assertIn("} finally {", fin)
        finally_part = fin[fin.index("} finally {"):]
        self.assertIn("Clear-LayoutFixTimer", finally_part)
        self.assertIn("$script:layoutFixRunning = $false", finally_part)
        self.assertIn("$script:layoutFixProc = $null", finally_part)
        self.assertIn("Set-LayoutFixMenuItem -Text '🧩 레이아웃 바로잡기 (Ctrl+Alt+W)' -Enabled $true", finally_part)
        self.assertIn("Sync-TrayIcon", finally_part)

    def test_duplicate_click_or_hotkey_is_logged_and_ignored(self):
        inv = _body(TEXT, "Invoke-LayoutFix")
        guard = inv.index("if ($script:layoutFixRunning) {")
        start = inv.index("[System.Diagnostics.Process]::Start($psi)")
        self.assertLess(guard, start)
        branch = inv[guard:start]
        self.assertIn("'layout-fix-skip'", branch)
        self.assertIn("reason = 'already-running'", branch)
        self.assertIn("return", branch)

    def test_shutdown_clears_layout_timer(self):
        self.assertIn("Stop-MonitorServer\r\nClear-LayoutFixTimer", TEXT)


class LayoutFixUxTest(unittest.TestCase):
    def test_spinner_frames_match_tui_and_menu_text_rotates(self):
        self.assertIn(f"$script:layoutFixSpinnerFrames = '{tui_style.SPINNER_FRAMES}'", TEXT)
        fmt = _body(TEXT, "Format-LayoutFixMenuText")
        self.assertIn("$frames = $script:layoutFixSpinnerFrames", fmt)
        self.assertIn("$spin = $frames[$script:layoutFixFrame % $frames.Length]", fmt)
        self.assertIn("레이아웃 정렬 중...", fmt)

    def test_busy_icon_tooltip_and_menu_item_feedback(self):
        inv = _body(TEXT, "Invoke-LayoutFix")
        self.assertIn("$icon.Icon = Get-LayoutFixBusyIcon", inv)
        busy = _body(TEXT, "Get-LayoutFixBusyIcon")
        self.assertIn("Get-DotIcon ([System.Drawing.Color]::DeepSkyBlue) ([System.Drawing.Color]::White)", busy)
        self.assertIn("Show-TrayBusyTip", inv)
        self.assertIn("Set-LayoutFixMenuItem -Text $spinText -Enabled $false", inv)
        tick = _body(TEXT, "Invoke-LayoutFixTick")
        self.assertIn("$tipText = \"$script:appName · $spinText\"", tick)
        # NotifyIcon.Text 63자 제한 준수.
        self.assertIn("if ($tipText.Length -gt 63) { $tipText = $tipText.Substring(0, 63) }", tick)
        self.assertIn("if ($icon.Text -ne $tipText) { $icon.Text = $tipText }", tick)
        self.assertIn("Set-LayoutFixMenuItem -Text $spinText -Enabled $false", tick)

    def test_sync_tray_icon_guard_and_menu_signature(self):
        sync = _body(TEXT, "Sync-TrayIcon")
        guard_idx = sync.index("if (-not $script:layoutFixRunning) {")
        text_idx = sync.index("if ($icon.Text -ne $text) { $icon.Text = $text }")
        icon_idx = sync.index("if (-not [object]::ReferenceEquals($icon.Icon, $dotIcon)) { $icon.Icon = $dotIcon }")
        self.assertLess(guard_idx, text_idx)
        self.assertLess(guard_idx, icon_idx)
        self.assertIn("|layout=$($script:layoutFixRunning)", sync)
        # 메뉴 재생성 때도 실행 중이면 비활성화 스피너 항목을 만든다.
        self.assertIn("if ($script:layoutFixRunning) {", sync)
        self.assertIn("$layoutItem = $menu.Items.Add((Format-LayoutFixMenuText))", sync)
        self.assertIn("$layoutItem.Enabled = $false", sync)
        self.assertIn("$script:layoutFixItem = $layoutItem", sync)
        # 메뉴가 열린 동안 Sync가 건너뛴 뒤 닫히면 즉시 복원한다.
        self.assertIn("$menu.Add_Closed({ try { Sync-TrayIcon } catch { Write-TrayError 'menu-closed' $_ } })", TEXT)

    def test_balloon_only_for_slow_run_or_failure(self):
        inv = _body(TEXT, "Invoke-LayoutFix")
        # 시작 풍선 없음.
        self.assertNotIn("Show-TrayNotice", inv)
        self.assertNotIn("레이아웃 정렬 중", inv)
        tick = _body(TEXT, "Invoke-LayoutFixTick")
        slow_idx = tick.index("$script:layoutFixSlowNoticeShown")
        notice_idx = tick.index("Show-TrayNotice -Text \"레이아웃 정렬 중... ($($script:layoutFixWorkspace))\" -TipIcon 'Info'")
        self.assertLess(slow_idx, notice_idx)
        self.assertIn("$totalMs -ge $script:layoutFixSlowNoticeMs", tick)
        # 성공은 풍선 없음, 실패(또는 보정 오류)만 풍선.
        fin = _body(TEXT, "Invoke-LayoutFixFinish")
        self.assertEqual(fin.count("Show-TrayNotice"), 2)
        self.assertIn("if (-not $outcome.Ok) {", fin)
        self.assertIn("Show-TrayNotice -Text $noticeText -TipIcon $outcome.TipIcon", fin)
        self.assertLess(fin.index("if (-not $outcome.Ok) {"), fin.index("Show-TrayNotice -Text $noticeText"))


class LayoutFixLibTest(unittest.TestCase):
    def test_lib_dot_source_has_no_side_effects_and_no_syntax(self):
        leftover = _strip_functions(LIB_TEXT)
        code_lines = [ln for ln in leftover.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        self.assertEqual(code_lines, [])
        self.assertEqual(_code_only(leftover), "")

    def test_add_type_guarded_once_and_precompiled_at_startup(self):
        init = _body(LIB_TEXT, "Initialize-LayoutFixApi")
        self.assertIn("if (-not ('LayoutFixWin' -as [type])) {", init)
        self.assertLess(init.index("if (-not ('LayoutFixWin' -as [type])) {"), init.index("Add-Type -TypeDefinition"))
        self.assertEqual(LIB_TEXT.count("class LayoutFixWin"), 1)
        self.assertEqual(TEXT.count("class LayoutFixWin"), 0)
        self.assertEqual(LIB_TEXT.count("Add-Type -TypeDefinition"), 1)
        self.assertIn("try { Initialize-LayoutFixApi } catch { Write-Verbose $_.Exception.Message }", TEXT)
        pre_idx = TEXT.index("# Precompile the layout-fix user32 declarations")
        sync_idx = TEXT.index("Sync-TrayIcon\r\nWrite-LogConsole 'silent-hub' \"tray started")
        self.assertLess(pre_idx, sync_idx)

    def test_window_rect_correction_rules_preserved(self):
        body = _body(LIB_TEXT, "Sync-LayoutFixWindow")
        # 정확도 규칙: maximized/IsZoomed 스킵, 다를 때만 SetWindowPos.
        self.assertIn("if ($app.maximized) { $result.Skipped++; continue }", body)
        self.assertIn("if ([LayoutFixWin]::IsZoomed($h)) { $result.Skipped++; continue }", body)
        self.assertIn("if (($rect.R - $rect.L) -ne $tw -or ($rect.B - $rect.T) -ne $th -or $rect.L -ne $tx -or $rect.T -ne $ty) {", body)
        self.assertIn("[void][LayoutFixWin]::SetWindowPos($h, [IntPtr]::Zero, $tx, $ty, $tw, $th, 0x0014)", body)
        self.assertIn("$result.Corrected++", body)
        self.assertIn("$result.Missing++", body)
        # CLI 종료 후 새로 읽는다(workspace 파일·Get-Process 캐싱 없음).
        self.assertIn("$set = Get-LayoutFixWorkspace -Workspace $Workspace", body)
        self.assertIn("$proc = Get-Process -Name $exe -ErrorAction SilentlyContinue |", body)

    def test_bounded_recheck_after_correction(self):
        body = _body(LIB_TEXT, "Sync-LayoutFixWindow")
        self.assertIn("[int]$MaxRecheckRounds = 2", body)
        self.assertIn("[int]$RecheckDelayMs = 60", body)
        self.assertIn("for ($round = 1; $round -le $MaxRecheckRounds; $round++) {", body)
        self.assertIn("$result.Recorrected++", body)
        self.assertIn("if (-not $movedAgain) { break }", body)
        self.assertIn("$targets += [pscustomobject]@{ Handle = $h; X = $tx; Y = $ty; Width = $tw; Height = $th }", body)

    def test_exit_code_mapping_covers_contract_and_generic_failure(self):
        outcome = _body(LIB_TEXT, "Get-LayoutFixOutcome")
        for code in (0, 2, 3, 4, 6, 9, 10, 12):
            self.assertRegex(outcome, rf"(?m)^\s+{code} \{{")
        self.assertIn("default {", outcome)
        self.assertIn('레이아웃 정렬에 실패했습니다 (코드 $ExitCode).', outcome)
        self.assertIn("param([int]$ExitCode)", outcome)
        self.assertIn("Ok = $true", outcome)
        self.assertIn("Ok = $false", outcome)

    def test_cli_lookup_and_workspace_helpers(self):
        cli = _body(LIB_TEXT, "Get-LayoutFixCliPath")
        self.assertIn("PowerToys.WorkspacesCLI.exe", cli)
        self.assertIn("PowerToys.Workspaces.CLI.exe", cli)
        self.assertIn("$env:ProgramFiles", cli)
        self.assertIn("$env:LOCALAPPDATA", cli)
        ws = _body(LIB_TEXT, "Get-LayoutFixWorkspace")
        self.assertIn("workspaces.json", _body(LIB_TEXT, "Get-LayoutFixWorkspaceFile"))
        self.assertIn("Where-Object { $_.name -eq $Workspace }", ws)
        self.assertIn("Select-Object -First 1", ws)

    def test_standalone_script_is_thin_wrapper_using_lib(self):
        self.assertIn(". (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'layout-fix-lib.ps1')", SCRIPT_TEXT)
        self.assertNotIn("Add-Type", SCRIPT_TEXT)
        self.assertNotIn("class LayoutFixWin", SCRIPT_TEXT)
        self.assertNotIn("SetWindowPos", SCRIPT_TEXT)
        for fn in ("Get-LayoutFixCliPath", "Sync-LayoutFixWindow", "Get-LayoutFixOutcome"):
            self.assertIn(fn, SCRIPT_TEXT)
        self.assertIn("--timeout 60", SCRIPT_TEXT)
        self.assertIn("if ($null -ne $LASTEXITCODE) { [int]$LASTEXITCODE } else { -1 }", SCRIPT_TEXT)
        self.assertIn("exit $exitCode", SCRIPT_TEXT)

    def test_ps1_bom_and_crlf(self):
        for path, needs_bom in ((LIB, True), (TRAY, True), (SCRIPT, False)):
            raw = path.read_bytes()
            self.assertEqual(raw[:3] == b"\xef\xbb\xbf", needs_bom, path.name)
            body = raw[3:] if needs_bom else raw
            text = body.decode("utf-8")
            self.assertEqual(text.count("\r\n"), text.count("\n"), path.name)


class LayoutFixInstrumentationTest(unittest.TestCase):
    def test_logfmt_start_and_done_fields(self):
        inv = _body(TEXT, "Invoke-LayoutFix")
        self.assertIn("'layout-fix-start'", inv)
        fin = _body(TEXT, "Invoke-LayoutFixFinish")
        self.assertIn("'layout-fix-done'", fin)
        for field in ("cli_ms", "correct_ms", "total_ms", "exit_code",
                      "corrected", "skipped", "missing", "recorrected"):
            self.assertIn(f"{field} = ", fin)
        # 시작 시각·CLI 종료 시각·보정 시간을 각각 잰다.
        self.assertIn("$script:layoutFixStarted = [System.Diagnostics.Stopwatch]::StartNew()", inv)
        self.assertIn("$script:layoutFixCliWatch = [System.Diagnostics.Stopwatch]::StartNew()", inv)
        self.assertIn("$correctSw = [System.Diagnostics.Stopwatch]::StartNew()", fin)
        self.assertIn("$adjust = Sync-LayoutFixWindow -Workspace $wsName", fin)
        self.assertIn("$correctSw.Stop()", fin)
        self.assertIn("$cliMs = if ($null -ne $cliSw) { [int][Math]::Round($cliSw.Elapsed.TotalMilliseconds) } else { 0 }", fin)
        self.assertIn("$totalMs = if ($null -ne $totalSw) { [int][Math]::Round($totalSw.Elapsed.TotalMilliseconds) } else { 0 }", fin)
        self.assertIn("$corrected = [int]$adjust.Corrected", fin)
        self.assertIn("$skipped = [int]$adjust.Skipped", fin)
        self.assertIn("$missing = [int]$adjust.Missing", fin)
        self.assertIn("$recorrected = [int]$adjust.Recorrected", fin)


if __name__ == "__main__":
    unittest.main()
