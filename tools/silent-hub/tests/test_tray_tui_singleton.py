"""트레이 Open-Tui 싱글톤·창 포커스 복원·종료 동반 회귀 테스트.

트레이 아이콘 더블클릭(Open-Tui)이 TUI를 하나만 유지하고, 이미 살아 있으면
새 콘솔을 띄우지 않고 기존 창을 최소화에서 복원(SW_RESTORE)한 뒤 1번 메인모니터
작업 영역(rcWork) 정중앙으로 옮기고 전면으로 가져오는지(포그라운드 호출 실패 시
AttachThreadInput 폴백, Alt 키 주입 없음), 새 TUI 창도 같은 중앙 계산으로
배치되는지, 그리고 트레이가 종료되면 열려 있는 TUI(콘솔 래퍼 powershell.exe +
자식 python tui.py)도 함께 종료되는지를 tray-status.ps1 원문 계약으로 고정한다.

2027-01-03 보완(PR #210 후속): 중앙 계산은 WinForms WorkingArea 대신 GetWindowRect·
SetWindowPos와 같은 좌표계인 Win32 MonitorFromPoint(MONITOR_DEFAULTTOPRIMARY)+
GetMonitorInfoW의 rcWork를 쓰고, 이동 뒤 GetWindowRect로 실제 위치를 재확인해
2px 넘게 어긋나면 한 번 재보정한다. 다른 모니터에서 최대화된 창은 SW_RESTORE로
복원해 옮기고, 1번 모니터에서 최대화된 창만 건너뛴다. 결과는 headless conhost에서도
남도록 tmp\\logs\\tray-events.log에 logfmt(tui-center·tui-center-skip·tui-focus·
tui-handle-zero)로 기록하고, 핸들이 0이거나 숨은 콘솔(Windows Terminal 호스팅)이면
프로세스명·핸들·클래스·좌표를 진단 로그로 남긴다.

Windows 실기 실행은 미검증이며, PowerShell 실행 없이 정적 검사만 한다.
"""
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
TRAY_SCRIPT = HERE / "platform-windows" / "tray-status.ps1"
RAW_BYTES = TRAY_SCRIPT.read_bytes()
TEXT = TRAY_SCRIPT.read_text(encoding="utf-8-sig")


def _body(name):
    m = re.search(rf"function {re.escape(name)} \{{", TEXT)
    if m is None:
        raise AssertionError(f"function {name} not found")
    rest = TEXT[m.end():]
    # Top-level lines start with "function " or "$"; here-string C# lines are
    # indented or do not start with those, so this stops after the closing brace.
    nxt = re.search(r"\n(?:function |\$)", rest)
    return rest[: nxt.start()] if nxt else rest


class TrayTuiSingletonTest(unittest.TestCase):
    def test_open_tui_prunes_dead_handles(self):
        body = _body("Open-Tui")
        self.assertIn(
            "$script:tuiProcs = @($script:tuiProcs | Where-Object { $null -ne $_ -and -not $_.HasExited })",
            body,
        )
        prune_idx = body.index("Where-Object { $null -ne $_ -and -not $_.HasExited }")
        start_idx = body.index("Start-Process powershell.exe")
        self.assertLess(prune_idx, start_idx)

    def test_open_tui_focuses_live_window_without_spawning_duplicate(self):
        body = _body("Open-Tui")
        focus_block = (
            "if ($script:tuiProcs.Count -gt 0) {\n"
            "            # Singleton: focus the existing TUI instead of opening a second console.\n"
            "            Show-TuiWindow -Proc $script:tuiProcs[0]\n"
            "            return\n"
            "        }"
        )
        self.assertIn(focus_block, body)
        focus_idx = body.index("Show-TuiWindow -Proc $script:tuiProcs[0]")
        start_idx = body.index("Start-Process powershell.exe")
        self.assertLess(focus_idx, start_idx)
        # 살아 있는 분기가 먼저 return하므로 새 콘솔은 프로세스가 없을 때만 한 번 뜬다.
        self.assertEqual(body.count("Start-Process powershell.exe"), 1)
        self.assertIn("return", body[focus_idx:start_idx])

    def test_show_tui_window_restores_minimized_window_then_centers_then_focuses(self):
        body = _body("Show-TuiWindow")
        self.assertIn("MainWindowHandle", body)
        # 최소화(iconic)일 때만 SW_RESTORE(9)로 동기 복원한다.
        self.assertIn("if ([SilentHub.TuiWindow]::IsIconic($hwnd)) {", body)
        self.assertIn("[void][SilentHub.TuiWindow]::ShowWindow($hwnd, 9)", body)
        # 이미 떠 있는 창을 1번 메인모니터 작업 영역 정중앙으로 옮긴다(새 창과 같은 정본 함수).
        self.assertIn("Set-TuiWindowCentered -Hwnd $hwnd -Proc $Proc", body)
        # 전면 표시·포커스는 실패 폴백을 포함한 헬퍼가 맡는다.
        self.assertIn("if (Invoke-TuiWindowForeground -Hwnd $hwnd) {", body)
        restore_idx = body.index("ShowWindow($hwnd, 9)")
        center_idx = body.index("Set-TuiWindowCentered -Hwnd $hwnd -Proc $Proc")
        focus_idx = body.index("Invoke-TuiWindowForeground -Hwnd $hwnd")
        # 최소화 복원 -> 메인모니터 정중앙 이동 -> 전면 표시 순서.
        self.assertLess(restore_idx, center_idx)
        self.assertLess(center_idx, focus_idx)
        # 복원 뒤 IsIconic이 풀릴 때까지 잠깐 기다려 복원된 창 사각형으로 중앙을 계산한다.
        wait_idx = body.index("while ([SilentHub.TuiWindow]::IsIconic($hwnd) -and [DateTime]::UtcNow -lt $restoreDeadline)")
        self.assertLess(restore_idx, wait_idx)
        self.assertLess(wait_idx, center_idx)
        # 결과(성공/실패)를 로그로 남긴다.
        self.assertIn('Write-LogConsole \'silent-hub\' "tui focused pid=$($Proc.Id)"', body)
        self.assertIn('Write-LogConsole \'silent-hub\' "WARN tui focus failed pid=$($Proc.Id)"', body)
        self.assertLess(
            focus_idx,
            body.index("WARN tui focus failed pid=$($Proc.Id)"),
        )

    def test_no_async_restore_remains(self):
        # ShowWindowAsync(비동기)는 복원 직후 GetWindowRect가 최소화 좌표를 읽을 수 있어 쓰지 않는다.
        self.assertNotIn("ShowWindowAsync", TEXT)

    def test_user32_declarations_are_singleton(self):
        # user32/kernel32 선언은 파일 전체에 한 번씩만 둔다(중복 타입 정의 방지).
        self.assertEqual(TEXT.count("ShowWindow(IntPtr hWnd, int nCmdShow)"), 1)
        self.assertEqual(TEXT.count("IsIconic(IntPtr hWnd)"), 1)
        # headless-ok: assertion text only
        self.assertEqual(TEXT.count("SetForegroundWindow(IntPtr hWnd)"), 1)
        # headless-ok: assertion text only
        self.assertEqual(TEXT.count("BringWindowToTop(IntPtr hWnd)"), 1)
        self.assertEqual(TEXT.count("public static extern IntPtr GetForegroundWindow()"), 1)
        self.assertEqual(TEXT.count("GetWindowThreadProcessId(IntPtr hWnd, out uint processId)"), 1)
        self.assertEqual(TEXT.count("AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach)"), 1)
        self.assertEqual(TEXT.count("public static extern uint GetCurrentThreadId()"), 1)
        self.assertEqual(TEXT.count("GetWindowRect(IntPtr hWnd, out RECT rect)"), 1)
        self.assertEqual(TEXT.count("SetWindowPos(IntPtr hWnd, IntPtr after"), 1)
        self.assertEqual(TEXT.count("IsZoomed(IntPtr hWnd)"), 1)
        self.assertEqual(TEXT.count("IsWindowVisible(IntPtr hWnd)"), 1)

    def test_win32_monitor_declarations_are_singleton(self):
        # DPI·모니터 좌표계 정본: MonitorFromPoint/MonitorFromWindow/GetMonitorInfoW와 MONITORINFO.
        self.assertEqual(TEXT.count("MonitorFromPoint(POINT pt, uint flags)"), 1)
        self.assertEqual(TEXT.count("MonitorFromWindow(IntPtr hWnd, uint flags)"), 1)
        self.assertEqual(TEXT.count("GetMonitorInfoW(IntPtr hMonitor, ref MONITORINFO info)"), 1)
        self.assertEqual(TEXT.count("struct MONITORINFO"), 1)
        self.assertIn("public struct MONITORINFO { public int cbSize; public RECT rcMonitor; public RECT rcWork; public uint dwFlags; }", TEXT)
        self.assertIn("public const uint MONITOR_DEFAULTTOPRIMARY = 1;", TEXT)
        self.assertIn("public const uint MONITOR_DEFAULTTONEAREST = 2;", TEXT)
        # 창 진단용 클래스·제목·열거 선언도 한 번씩만 둔다.
        self.assertEqual(TEXT.count("GetClassNameW(IntPtr hWnd, StringBuilder name, int maxCount)"), 1)
        self.assertEqual(TEXT.count("GetWindowTextW(IntPtr hWnd, StringBuilder text, int maxCount)"), 1)
        self.assertEqual(TEXT.count("EnumWindows(EnumWindowsCallback callback, IntPtr lParam)"), 1)
        self.assertEqual(TEXT.count("FindProcessWindow(int processId)"), 1)

    def test_add_type_guarded_against_duplicate_type_error(self):
        body = _body("Initialize-TuiWindowApi")
        guard_idx = body.index("if ('SilentHub.TuiWindow' -as [type]) {")
        add_idx = body.index("Add-Type -TypeDefinition")
        self.assertLess(guard_idx, add_idx)
        self.assertEqual(body.count("Add-Type -TypeDefinition"), 1)
        # 다른 Add-Type 선언과 섞이지 않게 새 타입은 하나뿐이다.
        self.assertEqual(TEXT.count("class TuiWindow"), 1)

    def test_primary_work_area_uses_win32_monitor_rcwork(self):
        body = _body("Get-TuiPrimaryWorkArea")
        # MonitorFromPoint({0,0}, MONITOR_DEFAULTTOPRIMARY)로 1번 모니터를 얻는다.
        self.assertIn("$point = New-Object SilentHub.TuiWindow+POINT", body)
        self.assertIn("$monitor = [SilentHub.TuiWindow]::MonitorFromPoint($point, [SilentHub.TuiWindow]::MONITOR_DEFAULTTOPRIMARY)", body)
        # GetMonitorInfoW로 받은 MONITORINFO의 rcWork(작업 표시줄 제외)를 작업 영역으로 쓴다.
        self.assertIn("$info = New-Object SilentHub.TuiWindow+MONITORINFO", body)
        self.assertIn("$info.cbSize = [System.Runtime.InteropServices.Marshal]::SizeOf([type][SilentHub.TuiWindow+MONITORINFO])", body)
        self.assertIn("if ([SilentHub.TuiWindow]::GetMonitorInfoW($monitor, [ref]$info)) {", body)
        work_idx = body.index("$work = $info.rcWork")
        left_idx = body.index("Left = [int]$work.Left")
        width_idx = body.index("Width = [int]($work.Right - $work.Left)")
        height_idx = body.index("Height = [int]($work.Bottom - $work.Top)")
        self.assertLess(work_idx, left_idx)
        self.assertLess(left_idx, width_idx)
        self.assertLess(width_idx, height_idx)
        self.assertIn("Source = 'GetMonitorInfoW'", body)
        # Win32 호출이 실패할 때만 WinForms WorkingArea로 폴백한다.
        fallback_idx = body.index("$fallback = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea")
        self.assertLess(height_idx, fallback_idx)
        self.assertIn("Source = 'WinForms'", body)

    def test_centered_move_works_for_both_new_and_existing_windows(self):
        body = _body("Set-TuiWindowCentered")
        # 새 창(-Proc)과 이미 떠 있는 창(-Hwnd) 모두 받는다.
        self.assertIn("param([System.Diagnostics.Process]$Proc, [IntPtr]$Hwnd = [IntPtr]::Zero, [int]$TimeoutMs = 3000)", body)
        # 핸들이 없으면 프로세스 창 핸들이 붙을 때까지 기다린다(새 창 경로).
        self.assertIn("$Hwnd = $Proc.MainWindowHandle", body)
        wait_idx = body.index("if ($Hwnd -eq [IntPtr]::Zero) {")
        handle_idx = body.index("$Hwnd = $Proc.MainWindowHandle")
        self.assertLess(wait_idx, handle_idx)
        # WorkingArea 대신 Win32 GetMonitorInfoW의 rcWork로 중앙을 계산한다(같은 좌표계).
        self.assertIn("$workArea = Get-TuiPrimaryWorkArea", body)
        self.assertNotIn("$area = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea", body)
        self.assertIn("$x = [int]$workArea.Left + [Math]::Max(0, [int](($workArea.Width - $winW) / 2))", body)
        self.assertIn("$y = [int]$workArea.Top + [Math]::Max(0, [int](($workArea.Height - $winH) / 2))", body)
        self.assertIn("[SilentHub.TuiWindow]::SetWindowPos($Hwnd, [IntPtr]::Zero, $x, $y, $winW, $winH, 0x0014)", body)
        # 현재 창 크기는 그대로 두고 위치만 정중앙으로 옮긴다(SetWindowPos 너비·높이 = 현재 winW·winH).
        self.assertIn("$winW = [int]($rect.Right - $rect.Left)", body)
        self.assertIn("$winH = [int]($rect.Bottom - $rect.Top)", body)

    def test_centered_move_verifies_actual_rect_and_recenters_once(self):
        body = _body("Set-TuiWindowCentered")
        # SetWindowPos 뒤 GetWindowRect(Get-TuiWindowRectInfo)로 실제 이동 결과를 다시 읽는다.
        first_move_idx = body.index("$moveOk = [SilentHub.TuiWindow]::SetWindowPos($Hwnd, [IntPtr]::Zero, $x, $y, $winW, $winH, 0x0014)")
        actual_idx = body.index("$actual = Get-TuiWindowRectInfo -Hwnd $Hwnd")
        self.assertLess(first_move_idx, actual_idx)
        # 2px를 넘게 어긋나면 현재 크기·위치로 한 번만 재보정한다.
        self.assertIn("$offTarget = ($null -eq $actual) -or ([Math]::Abs($actual.Left - $x) -gt 2) -or ([Math]::Abs($actual.Top - $y) -gt 2)", body)
        self.assertIn("if ($offTarget -or (-not $moveOk)) {", body)
        retry_idx = body.index("if ($offTarget -or (-not $moveOk)) {")
        recheck_idx = body.index("$actual = Get-TuiWindowRectInfo -Hwnd $Hwnd", retry_idx)
        self.assertLess(retry_idx, recheck_idx)
        # 재보정은 SetWindowPos 한 번만 더 호출한다(총 2회).
        self.assertEqual(body.count("$moveOk = [SilentHub.TuiWindow]::SetWindowPos("), 2)
        self.assertIn("$winW = $actual.Width", body)
        self.assertIn("$winH = $actual.Height", body)
        # 재보정 뒤에도 어긋나면 실패 이유와 오차를 로그에 정확히 남긴다.
        self.assertIn("$afterOffTarget = ($null -eq $actual) -or ([Math]::Abs($actual.Left - $x) -gt 2) -or ([Math]::Abs($actual.Top - $y) -gt 2)", body)
        self.assertIn("$failReason = if (-not $moveOk) { 'setwindowpos-failed' } else { 'move-offset' }", body)
        self.assertIn("WARN tui center off-target $label expected=$x,$y after=$afterText offset=$offsetText", body)
        self.assertIn("$offsetText = if ($null -ne $actual) { \"$($actual.Left - $x),$($actual.Top - $y)\" } else { '-' }", body)

    def test_maximized_on_primary_is_skipped_with_reason(self):
        body = _body("Set-TuiWindowCentered")
        zoom_idx = body.index("if ([SilentHub.TuiWindow]::IsZoomed($Hwnd)) {")
        self.assertLess(zoom_idx, body.index("$rect = New-Object SilentHub.TuiWindow+RECT"))
        # 창이 어느 모니터인지 MonitorFromWindow로 확인한다.
        self.assertIn("$winMonitor = [SilentHub.TuiWindow]::MonitorFromWindow($Hwnd, [SilentHub.TuiWindow]::MONITOR_DEFAULTTONEAREST)", body)
        monitor_idx = body.index("$winMonitor = [SilentHub.TuiWindow]::MonitorFromWindow")
        primary_idx = body.index("if ($workArea.Monitor -ne [IntPtr]::Zero -and $winMonitor -eq $workArea.Monitor) {")
        self.assertLess(monitor_idx, primary_idx)
        # 1번 모니터에서 최대화된 창만 그대로 두고 이유를 남긴다.
        self.assertIn('Write-LogConsole \'silent-hub\' "tui center skipped (maximized) $label"', body)
        self.assertIn("Write-TuiEvent -Level 'info' -EventName 'tui-center-skip' -Hwnd $hwndText -ProcessId $pidText -Before $beforeText -WorkArea $workText -Reason 'maximized-primary' -Process $procName", body)
        skip_idx = body.index("Reason 'maximized-primary'")
        restore_idx = body.index("ShowWindow($Hwnd, 9)")
        self.assertLess(skip_idx, restore_idx)
        # 최대화여도 복원 뒤 전면 포커스는 그대로 시도한다(Show-TuiWindow가 center 다음에 호출).
        show = _body("Show-TuiWindow")
        self.assertLess(
            show.index("Set-TuiWindowCentered -Hwnd $hwnd -Proc $Proc"),
            show.index("Invoke-TuiWindowForeground -Hwnd $hwnd"),
        )

    def test_maximized_on_other_monitor_is_restored_and_recentered(self):
        body = _body("Set-TuiWindowCentered")
        zoom_idx = body.index("if ([SilentHub.TuiWindow]::IsZoomed($Hwnd)) {")
        restore_idx = body.index("[void][SilentHub.TuiWindow]::ShowWindow($Hwnd, 9)")
        self.assertLess(zoom_idx, restore_idx)
        # 복원이 끝날 때까지 잠시 기다린 뒤 1번 모니터 중앙 계산으로 이어 간다.
        self.assertIn("while ([SilentHub.TuiWindow]::IsZoomed($Hwnd) -and [DateTime]::UtcNow -lt $zoomDeadline) {", body)
        wait_idx = body.index("while ([SilentHub.TuiWindow]::IsZoomed($Hwnd) -and [DateTime]::UtcNow -lt $zoomDeadline) {")
        self.assertLess(restore_idx, wait_idx)
        reason_idx = body.index("$reason = 'maximized-other-monitor'")
        self.assertLess(wait_idx, reason_idx)
        self.assertLess(reason_idx, body.index("$rect = New-Object SilentHub.TuiWindow+RECT"))
        # 복원 뒤의 사각형을 before로 다시 읽는다.
        self.assertGreaterEqual(body.count("$rectBefore = Get-TuiWindowRectInfo -Hwnd $Hwnd"), 2)
        self.assertIn("-Reason $reason", body)

    def test_foreground_uses_attach_thread_input_fallback_without_alt_key(self):
        body = _body("Invoke-TuiWindowForeground")
        self.assertIn("[SilentHub.TuiWindow]::SetForegroundWindow($Hwnd)", body)
        self.assertIn("[SilentHub.TuiWindow]::GetForegroundWindow()", body)
        self.assertIn("[SilentHub.TuiWindow]::GetWindowThreadProcessId($fg, [ref]$fgPid)", body)
        self.assertIn("[SilentHub.TuiWindow]::GetCurrentThreadId()", body)
        self.assertIn("[SilentHub.TuiWindow]::AttachThreadInput($thisThread, $fgThread, $true)", body)
        self.assertIn("[SilentHub.TuiWindow]::BringWindowToTop($Hwnd)", body)
        self.assertIn("[SilentHub.TuiWindow]::AttachThreadInput($thisThread, $fgThread, $false)", body)
        # Alt 키를 누르거나 키 입력을 주입하는 방식은 쓰지 않는다.
        for forbidden in ("keybd_event", "SendKeys", "VK_MENU", "0x12", "keybdinput"):
            self.assertNotIn(forbidden, body)
        first_fg_idx = body.index("SetForegroundWindow($Hwnd)")
        attach_idx = body.index("AttachThreadInput($thisThread, $fgThread, $true)")
        bring_idx = body.index("BringWindowToTop($Hwnd)")
        fallback_fg_idx = body.index("SetForegroundWindow($Hwnd)", first_fg_idx + 1)
        detach_idx = body.index("AttachThreadInput($thisThread, $fgThread, $false)")
        # 먼저 평소대로 시도 -> 실패 시 스레드 입력 연결 -> BringWindowToTop -> 재시도 -> 분리.
        self.assertLess(first_fg_idx, attach_idx)
        self.assertLess(attach_idx, bring_idx)
        self.assertLess(bring_idx, fallback_fg_idx)
        self.assertLess(fallback_fg_idx, detach_idx)
        # 분리는 finally에서 해야 실패해도 풀린다.
        self.assertIn("} finally {", body)
        finally_idx = body.index("} finally {")
        self.assertLess(fallback_fg_idx, finally_idx)
        self.assertLess(finally_idx, detach_idx)
        # 포커스 이동 API 사용 표시(headless-ok 검사).
        self.assertIn("headless-ok:", body)

    def test_new_tui_window_is_centered_on_primary_working_area(self):
        open_body = _body("Open-Tui")
        start_idx = open_body.index("Start-Process powershell.exe")
        center_idx = open_body.index("Set-TuiWindowCentered -Proc $proc")
        self.assertLess(start_idx, center_idx)
        self.assertEqual(open_body.count("Set-TuiWindowCentered"), 1)

    def test_zero_window_handle_logs_diagnostics_and_skips_relaunch(self):
        body = _body("Show-TuiWindow")
        zero_idx = body.index("if ($hwnd -eq [IntPtr]::Zero) {")
        restore_idx = body.index("IsIconic($hwnd)")
        self.assertLess(zero_idx, restore_idx)
        branch = body[zero_idx:restore_idx]
        self.assertIn("window handle is 0", branch)
        self.assertIn("return", branch)
        # MainWindowHandle 0이면 프로세스 소유 창을 찾아 클래스·제목·좌표까지 진단한다.
        self.assertIn("$diag = Get-TuiProcessWindowInfo -Proc $Proc -Hwnd $hwnd", branch)
        self.assertIn("-EventName 'tui-handle-zero'", branch)
        self.assertIn("-Before $diag.Rect", branch)
        self.assertIn("-Reason 'main-window-handle-zero'", branch)
        self.assertIn("-Process $procName", branch)
        self.assertIn("-WindowClass $diag.Class -WindowTitle $diag.Title", branch)
        self.assertIn("-ProbeHwnd $probeText", branch)
        self.assertLess(branch.index("window handle is 0"), branch.index("return"))

    def test_hidden_console_window_is_skipped_with_diagnostics(self):
        body = _body("Show-TuiWindow")
        info_idx = body.index("$winInfo = Get-TuiProcessWindowInfo -Proc $Proc -Hwnd $hwnd")
        hidden_idx = body.index("if ((-not $winInfo.Visible) -or ($winInfo.Class -eq 'PseudoConsoleWindow')) {")
        restore_idx = body.index("IsIconic($hwnd)")
        self.assertLess(info_idx, hidden_idx)
        self.assertLess(hidden_idx, restore_idx)
        branch = body[hidden_idx:restore_idx]
        # 숨은 콘솔(Windows Terminal 호스팅)은 옮기지 않고 진단 정보만 남긴 뒤 돌아간다.
        self.assertIn("-EventName 'tui-center-skip'", branch)
        self.assertIn("-Reason 'hidden-console'", branch)
        self.assertIn("-Before $winInfo.Rect", branch)
        self.assertIn("-Process $procName -WindowClass $winInfo.Class -WindowTitle $winInfo.Title", branch)
        self.assertIn("-Visible 'false'", branch)
        self.assertIn("return", branch)
        # 진단 헬퍼는 핸들이 0이면 EnumWindows로 프로세스 소유 창을 찾는다.
        helper = _body("Get-TuiProcessWindowInfo")
        self.assertIn("$target = [SilentHub.TuiWindow]::FindProcessWindow($Proc.Id)", helper)
        self.assertIn("GetClassNameW($target, $cls, $cls.Capacity)", helper)
        self.assertIn("GetWindowTextW($target, $title, $title.Capacity)", helper)
        self.assertIn("$info.Visible = [SilentHub.TuiWindow]::IsWindowVisible($target)", helper)
        self.assertIn("Get-TuiWindowRectInfo -Hwnd $target", helper)

    def test_tray_events_logfmt_records_structured_fields(self):
        body = _body("Write-TuiEvent")
        # 정본 logfmt 헬퍼(Write-LogfmtFile)로 tmp\logs\tray-events.log에 남긴다.
        self.assertIn("$trayLog = Join-Path $repoRoot 'tmp\\logs\\tray-events.log'", body)
        self.assertIn("Write-LogfmtFile $trayLog $Level $EventName $fields", body)
        for field in ("hwnd", "pid", "before", "after", "work_area", "reason"):
            self.assertIn(f"{field} = $", body)
        # 기록 실패가 본 동작을 막지 않도록 콘솔 경고로만 남긴다.
        self.assertIn("WARN tui event log failed event=$EventName", body)
        # 요청한 네 이벤트가 코드에 모두 있다.
        for event in ("'tui-center'", "'tui-center-skip'", "'tui-focus'", "'tui-handle-zero'"):
            self.assertIn(f"-EventName {event}", TEXT)
        center = _body("Set-TuiWindowCentered")
        self.assertIn("-WorkArea $workText", center)
        self.assertIn("$reason = 'centered'", center)
        self.assertIn("-Reason $reason", center)
        self.assertIn("-Reason 'maximized-primary'", center)
        self.assertIn("$reason = 'maximized-other-monitor'", center)
        self.assertIn("-Reason 'handle-zero-timeout'", center)

    def test_focus_outcomes_log_tui_focus_event(self):
        body = _body("Show-TuiWindow")
        success_idx = body.index("Write-LogConsole 'silent-hub' \"tui focused pid=$($Proc.Id)\"")
        success_event_idx = body.index("-EventName 'tui-focus'", success_idx)
        fail_idx = body.index("WARN tui focus failed pid=$($Proc.Id)")
        fail_event_idx = body.index("-EventName 'tui-focus'", fail_idx)
        self.assertLess(success_idx, success_event_idx)
        self.assertLess(success_event_idx, fail_idx)
        self.assertLess(fail_idx, fail_event_idx)
        self.assertIn("-Reason 'focused'", body)
        self.assertIn("-Reason 'focus-failed'", body)
        # 포커스 시도 전후 좌표도 함께 남긴다.
        self.assertIn("$rectBefore = Get-TuiWindowRectInfo -Hwnd $hwnd", body)
        self.assertIn("$rectAfter = Get-TuiWindowRectInfo -Hwnd $hwnd", body)
        self.assertIn("-Before $beforeText -After $afterText", body)

    def test_open_tui_starts_single_and_ties_it_to_child_job(self):
        body = _body("Open-Tui")
        self.assertEqual(body.count("$script:tuiProcs += $proc"), 1)
        self.assertIn("Register-ChildProcess -Proc $proc -Label 'tui'", body)
        self.assertIn("JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000", TEXT)
        limit = [ln for ln in TEXT.splitlines() if "info.Basic.LimitFlags" in ln]
        self.assertEqual(len(limit), 1)
        self.assertIn("JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE", limit[0])
        # BREAKAWAY_OK는 restart-hub.ps1 도우미만 분리되게 두고 TUI는 Job에 남긴다.
        self.assertIn("JOB_OBJECT_LIMIT_BREAKAWAY_OK", limit[0])

    def test_close_tui_process_kills_console_and_python_tree(self):
        body = _body("Close-TuiProcess")
        self.assertIn("taskkill.exe /PID $p.Id /T /F", body)
        self.assertNotIn("$p.Kill()", body)
        self.assertIn("Name='powershell.exe'", body)
        self.assertIn("Name='python.exe' OR Name='pythonw.exe'", body)
        self.assertIn("Where-Object { $_.CommandLine -like '*silent-hub*tui.py*' }", body)
        self.assertIn("$script:tuiProcs = @()", body)

    def test_self_update_uses_safe_pull_instead_of_skipping_dirty_tree(self):
        # 로컬 변경이 있어도 자동 pull을 건너뛰지 않고 safe_pull.py 정본을 쓴다.
        update = _body("Invoke-TraySelfUpdate")
        self.assertIn("safe_pull.py", update)
        self.assertIn("'--apply'", update)
        self.assertNotIn("자동 pull을 건너뛰었습니다", update)
        self.assertNotIn("status --porcelain -- tools/silent-hub", update)

    def test_hub_exit_paths_close_tui(self):
        # Exit indicator 메뉴
        exit_click = [ln for ln in TEXT.splitlines() if "$e.Add_Click(" in ln]
        self.assertEqual(len(exit_click), 1)
        self.assertIn("Close-TuiProcess", exit_click[0])
        # 트레이 재시작 메뉴와 tmp/tray-exit.flag 공식 종료 요청
        self.assertEqual(TEXT.count("Stop-ModuleTree; Close-TuiProcess"), 2)
        flag_idx = TEXT.index("if (Test-Path $exitFlag) {")
        flag_block = TEXT[flag_idx:TEXT.index("return", flag_idx)]
        self.assertIn("Close-TuiProcess", flag_block)
        # 업데이트 재시작 경로
        update = _body("Invoke-TraySelfUpdate")
        restart_idx = update.index("Invoke-HubRelaunch")
        exit_idx = update.index("[System.Windows.Forms.Application]::Exit()", restart_idx)
        self.assertIn("Close-TuiProcess", update[restart_idx:exit_idx])
        # 메시지 루프 종료 뒤 공통 정리
        run_idx = TEXT.index("[System.Windows.Forms.Application]::Run()")
        tail = TEXT[run_idx:]
        cleanup_idx = tail.index("Stop-AdSkipWatcher")
        self.assertIn("Close-TuiProcess", tail[:cleanup_idx])
        # 함수 정의 1 + 호출 5곳 이상
        self.assertGreaterEqual(TEXT.count("Close-TuiProcess"), 6)

    def test_script_keeps_utf8_bom_and_crlf(self):
        # PowerShell 5.1이 한글 주석을 잘못 읽지 않도록 UTF-8 BOM과 CRLF를 유지한다.
        self.assertTrue(RAW_BYTES.startswith(b"\xef\xbb\xbf"))
        self.assertGreater(RAW_BYTES.count(b"\r\n"), 0)
        self.assertEqual(RAW_BYTES.count(b"\r\n"), RAW_BYTES.count(b"\n"))
        self.assertNotIn(b"\r\r\n", RAW_BYTES)


if __name__ == "__main__":
    unittest.main()
