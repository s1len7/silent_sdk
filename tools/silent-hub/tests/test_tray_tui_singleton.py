"""트레이 Open-Tui 싱글톤·창 포커스 복원·종료 동반 회귀 테스트.

트레이 아이콘 더블클릭(Open-Tui)이 TUI를 하나만 유지하고, 이미 살아 있으면
새 콘솔을 띄우지 않고 기존 창을 최소화에서 복원(SW_RESTORE)한 뒤 1번 메인모니터
WorkingArea 정중앙으로 옮기고 전면으로 가져오는지(포그라운드 호출 실패 시
AttachThreadInput 폴백, Alt 키 주입 없음), 새 TUI 창도 같은 중앙 계산으로
배치되는지, 그리고 트레이가 종료되면 열려 있는 TUI(콘솔 래퍼 powershell.exe +
자식 python tui.py)도 함께 종료되는지를 tray-status.ps1 원문 계약으로 고정한다.

Windows 실기 실행은 미검증이며, PowerShell 실행 없이 정적 검사만 한다.
"""
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
TRAY_SCRIPT = HERE / "platform-windows" / "tray-status.ps1"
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
        # 이미 떠 있는 창을 1번 메인모니터 WorkingArea 정중앙으로 옮긴다(새 창과 같은 정본 함수).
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

    def test_add_type_guarded_against_duplicate_type_error(self):
        body = _body("Initialize-TuiWindowApi")
        guard_idx = body.index("if ('SilentHub.TuiWindow' -as [type]) {")
        add_idx = body.index("Add-Type -TypeDefinition")
        self.assertLess(guard_idx, add_idx)
        self.assertEqual(body.count("Add-Type -TypeDefinition"), 1)
        # 다른 Add-Type 선언과 섞이지 않게 새 타입은 하나뿐이다.
        self.assertEqual(TEXT.count("class TuiWindow"), 1)

    def test_centered_move_works_for_both_new_and_existing_windows(self):
        body = _body("Set-TuiWindowCentered")
        # 새 창(-Proc)과 이미 떠 있는 창(-Hwnd) 모두 받는다.
        self.assertIn("param([System.Diagnostics.Process]$Proc, [IntPtr]$Hwnd = [IntPtr]::Zero, [int]$TimeoutMs = 3000)", body)
        # 핸들이 없으면 프로세스 창 핸들이 붙을 때까지 기다린다(새 창 경로).
        self.assertIn("$Hwnd = $Proc.MainWindowHandle", body)
        wait_idx = body.index("if ($Hwnd -eq [IntPtr]::Zero) {")
        handle_idx = body.index("$Hwnd = $Proc.MainWindowHandle")
        self.assertLess(wait_idx, handle_idx)
        # PR #115의 웹 위젯(open-web-widget.ps1)과 같은 WorkingArea 중앙 계산을 쓴다.
        self.assertIn("[SilentHub.TuiWindow]::GetWindowRect($Hwnd, [ref]$rect)", body)
        self.assertIn("$area = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea", body)
        self.assertIn("$x = $area.X + [Math]::Max(0, [int](($area.Width - $winW) / 2))", body)
        self.assertIn("$y = $area.Y + [Math]::Max(0, [int](($area.Height - $winH) / 2))", body)
        self.assertIn("[SilentHub.TuiWindow]::SetWindowPos($Hwnd, [IntPtr]::Zero, $x, $y, $winW, $winH, 0x0014)", body)
        # 현재 창 크기는 그대로 두고 위치만 정중앙으로 옮긴다(SetWindowPos 너비·높이 = 현재 winW·winH).
        self.assertIn("$winW = [int]($rect.Right - $rect.Left)", body)
        self.assertIn("$winH = [int]($rect.Bottom - $rect.Top)", body)
        self.assertEqual(TEXT.count("GetWindowRect(IntPtr hWnd, out RECT rect)"), 1)
        self.assertEqual(TEXT.count("SetWindowPos(IntPtr hWnd, IntPtr after"), 1)

    def test_maximized_window_is_left_as_is_but_still_focused(self):
        body = _body("Set-TuiWindowCentered")
        zoom_idx = body.index("if ([SilentHub.TuiWindow]::IsZoomed($Hwnd)) {")
        rect_idx = body.index("GetWindowRect($Hwnd, [ref]$rect)")
        self.assertLess(zoom_idx, rect_idx)
        self.assertIn("IsZoomed", body)
        self.assertIn('Write-LogConsole \'silent-hub\' "tui center skipped (maximized) $label"', body)
        # 최대화여도 복원 뒤 전면 포커스는 그대로 시도한다(Show-TuiWindow가 center 다음에 호출).
        show = _body("Show-TuiWindow")
        self.assertLess(
            show.index("Set-TuiWindowCentered -Hwnd $hwnd -Proc $Proc"),
            show.index("Invoke-TuiWindowForeground -Hwnd $hwnd"),
        )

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

    def test_zero_window_handle_logs_and_skips_relaunch(self):
        body = _body("Show-TuiWindow")
        zero_idx = body.index("if ($hwnd -eq [IntPtr]::Zero) {")
        restore_idx = body.index("IsIconic($hwnd)")
        self.assertLess(zero_idx, restore_idx)
        branch = body[zero_idx:restore_idx]
        self.assertIn("window handle is 0", branch)
        self.assertIn("return", branch)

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


if __name__ == "__main__":
    unittest.main()
