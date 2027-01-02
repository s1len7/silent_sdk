"""Static regression tests for the Muse voice toggle tray global hotkey (Ctrl+Alt+M).

The tray script is Windows-only (WinForms message loop + user32 RegisterHotKey),
so these tests inspect the PowerShell source, the macro example config and the
docs without running PowerShell or touching a desktop session. Windows live
verification is tracked separately.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = HUB_DIR.parent.parent
if str(HUB_DIR) not in sys.path:
    sys.path.insert(0, str(HUB_DIR))

import macros  # noqa: E402

PLATFORM = HUB_DIR / "platform-windows"
TRAY = PLATFORM / "tray-status.ps1"
PLATFORM_README = PLATFORM / "README.md"
HUB_README = HUB_DIR / "README.md"
HUB_AGENTS = HUB_DIR / "AGENTS.md"
CONTROL_README = HUB_DIR / "control-chat-ui" / "README.md"
MACROS_EXAMPLE = HUB_DIR / "macros.example.json"


def _read(path: Path) -> str:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return fh.read()


TEXT = _read(TRAY)


def _body(text: str, name: str) -> str:
    start = text.index(f"function {name} {{")
    end = text.find("\r\n}\r\n", start)
    if end == -1:
        raise AssertionError(f"function end not found: {name}")
    return text[start:end + len("\r\n}\r\n")]


def _code_only(body: str) -> str:
    """주석·빈 줄을 뺀 코드 줄만 남긴다."""
    return "\n".join(ln for ln in body.replace("\r\n", "\n").splitlines()
                     if ln.strip() and not ln.lstrip().startswith("#"))


class MuseVoiceHotkeyRegistrationTests(unittest.TestCase):
    def test_second_hotkey_is_registered_next_to_layout_fix(self):
        self.assertIn("public class TrayHotkeyForm : Form {", TEXT)
        self.assertEqual(TEXT.count("RegisterHotKey"), 3)  # DllImport + 2 registrations
        self.assertIn("$script:hotkeyForm.Add_HotkeyPressed({ Invoke-LayoutFix })", TEXT)
        self.assertIn("$script:hotkeyForm.Add_MuseVoiceHotkeyPressed({ Invoke-MuseVoiceToggle })", TEXT)
        # id 1: MOD_ALT|MOD_CONTROL|MOD_NOREPEAT, VK_W (existing layout fix)
        self.assertIn("[TrayHotkeyForm]::RegisterHotKey($script:hotkeyForm.Handle, 1, 0x4003, 0x57)", TEXT)
        # id 2: MOD_ALT|MOD_CONTROL|MOD_NOREPEAT, VK_M (Muse voice toggle)
        self.assertIn("[TrayHotkeyForm]::RegisterHotKey($script:hotkeyForm.Handle, 2, 0x4003, 0x4D)", TEXT)
        self.assertIn("WARN Ctrl+Alt+M hotkey registration failed (already in use?)", TEXT)
        self.assertIn("'muse-voice-hotkey-failed'", TEXT)

    def test_wndproc_dispatches_by_hotkey_id(self):
        self.assertIn("int id = m.WParam.ToInt32();", TEXT)
        self.assertIn("if (id == 2 && MuseVoiceHotkeyPressed != null) MuseVoiceHotkeyPressed(this, EventArgs.Empty);", TEXT)
        self.assertIn("else if (id == 1 && HotkeyPressed != null) HotkeyPressed(this, EventArgs.Empty);", TEXT)

    def test_shutdown_unregisters_both_hotkeys_and_clears_timer(self):
        self.assertIn("[TrayHotkeyForm]::UnregisterHotKey($script:hotkeyForm.Handle, 1) | Out-Null", TEXT)
        self.assertIn("[TrayHotkeyForm]::UnregisterHotKey($script:hotkeyForm.Handle, 2) | Out-Null", TEXT)
        self.assertIn("Clear-LayoutFixTimer\r\nClear-MuseVoiceTimer\r\n", TEXT)
        clear = _body(TEXT, "Clear-MuseVoiceTimer")
        self.assertIn("$script:museVoiceTimer.Stop()", clear)
        self.assertIn("$script:museVoiceTimer.Dispose()", clear)
        self.assertIn("$script:museVoiceTimer = $null", clear)


class MuseVoiceHotkeyExecutionTests(unittest.TestCase):
    def test_helper_script_path_and_action(self):
        self.assertIn(
            "$script:museVoiceScript = Join-Path $coreDir 'control-chat-ui\\muse-voice-toggle.ps1'",
            TEXT,
        )
        inv = _body(TEXT, "Invoke-MuseVoiceToggle")
        self.assertIn('-Action toggle', inv)
        self.assertIn("$($script:museVoiceScript)", inv)

    def test_hidden_child_powershell_without_console_or_blocking(self):
        inv = _body(TEXT, "Invoke-MuseVoiceToggle")
        code = _code_only(inv).lower()
        self.assertIn("ProcessStartInfo", inv)
        self.assertIn("[System.Diagnostics.Process]::Start($psi)", inv)
        self.assertIn("$psi.FileName = 'powershell.exe'", inv)
        self.assertIn("$psi.Arguments = \"-NoProfile -NonInteractive -ExecutionPolicy Bypass -File", inv)
        self.assertIn("$psi.UseShellExecute = $false", inv)
        self.assertIn("$psi.CreateNoWindow = $true", inv)
        # No console flash, no pipe deadlock, no synchronous blocking call.
        self.assertNotIn("redirectstandard", code)
        self.assertNotIn("windowstyle", code)
        self.assertNotIn("start-process", code)
        self.assertNotIn("conhost", code)
        self.assertNotIn("add_exited", code)
        # 100ms WinForms timer polls exit on the UI message loop.
        self.assertIn("New-Object System.Windows.Forms.Timer", inv)
        self.assertIn("$museTimer.Interval = 100", inv)
        self.assertIn("$museTimer.Add_Tick({ Invoke-MuseVoiceToggleTick })", inv)
        self.assertIn("$museTimer.Start()", inv)
        self.assertNotIn("add_Exited", TEXT)

    def test_missing_helper_script_surfaces_error(self):
        inv = _body(TEXT, "Invoke-MuseVoiceToggle")
        self.assertIn("Test-Path -LiteralPath $script:museVoiceScript", inv)
        self.assertIn("Write-TrayError 'muse-voice-toggle'", inv)

    def test_busy_skip_guard_ignores_rapid_repeats(self):
        inv = _body(TEXT, "Invoke-MuseVoiceToggle")
        guard = inv.index("if ($script:museVoiceRunning) {")
        start = inv.index("[System.Diagnostics.Process]::Start($psi)")
        self.assertLess(guard, start)
        branch = inv[guard:start]
        self.assertIn("'muse-voice-skip'", branch)
        self.assertIn("reason = 'already-running'", branch)
        self.assertIn("return", branch)

    def test_tick_polls_exit_and_enforces_watchdog(self):
        self.assertRegex(TEXT, r"\$script:museVoiceWatchdogMs = 60000")
        tick = _body(TEXT, "Invoke-MuseVoiceToggleTick")
        self.assertIn("$proc.HasExited", tick)
        self.assertIn("$proc.ExitCode", tick)
        self.assertIn("Invoke-MuseVoiceToggleFinish -ExitCode $proc.ExitCode -TimedOut $false", tick)
        self.assertIn("$script:museVoiceWatchdogMs", tick)
        self.assertIn("Invoke-MuseVoiceToggleFinish -ExitCode -1 -TimedOut $true", tick)
        fin = _body(TEXT, "Invoke-MuseVoiceToggleFinish")
        self.assertIn("$proc.Kill()", fin)
        self.assertIn("} finally {", fin)
        finally_part = fin[fin.index("} finally {"):]
        self.assertIn("Clear-MuseVoiceTimer", finally_part)
        self.assertIn("$script:museVoiceRunning = $false", finally_part)
        self.assertIn("$script:museVoiceProc = $null", finally_part)
        self.assertIn("$script:museVoiceStarted = $null", finally_part)


class MuseVoiceHotkeyNoticeAndLogTests(unittest.TestCase):
    def test_failures_go_through_canonical_notice_and_hub_errors(self):
        fin = _body(TEXT, "Invoke-MuseVoiceToggleFinish")
        self.assertIn("if (-not $ok) {", fin)
        ok_branch = fin.index("if (-not $ok) {")
        self.assertLess(ok_branch, fin.index("Show-TrayNotice", ok_branch))
        self.assertIn("Show-TrayNotice -Text \"뮤즈 음성 토글 실패: $errorText\" -TipIcon 'Warning'", fin)
        self.assertIn("$fallbackText = \"뮤즈 음성 토글에 실패했습니다 (코드 $ExitCode).\"", fin)
        self.assertIn("Show-TrayNotice -Text $fallbackText -TipIcon 'Warning'", fin)
        self.assertIn("$timeoutText = \"뮤즈 음성 토글 응답이 없어 중단했습니다 (${seconds}초).\"", fin)
        self.assertIn("Show-TrayNotice -Text $timeoutText -TipIcon 'Warning'", fin)
        self.assertIn("Write-HubError -Source 'muse-voice-toggle' -Message $timeoutText -RepoRoot $repoRoot", fin)
        self.assertIn("Write-HubError -Source 'muse-voice-toggle' -Message $fallbackText -RepoRoot $repoRoot", fin)
        self.assertIn("Read-HubErrorStore -Path (Get-HubErrorStorePath -RepoRoot $repoRoot)", fin)
        self.assertIn("$store.ContainsKey('muse-voice-toggle')", fin)
        # Balloon API stays only in Show-TrayNotice; no start/success balloon.
        self.assertEqual(TEXT.count("ShowBalloonTip"), 1)
        self.assertNotIn("Show-TrayNotice", _body(TEXT, "Invoke-MuseVoiceToggle"))

    def test_logfmt_events_and_fields(self):
        inv = _body(TEXT, "Invoke-MuseVoiceToggle")
        self.assertIn("'muse-voice-start'", inv)
        self.assertIn("pid = $proc.Id", inv)
        self.assertIn("'muse-voice-skip'", inv)
        fin = _body(TEXT, "Invoke-MuseVoiceToggleFinish")
        self.assertIn("'muse-voice-done'", fin)
        for field in ("exit_code = ", "total_ms = ", "ok = "):
            self.assertIn(field, fin)
        self.assertIn("timed_out", fin)

    def test_macros_example_presses_the_wired_hotkey(self):
        loaded = macros.load_macros(MACROS_EXAMPLE)
        spec = loaded["muse-voice-toggle"]
        self.assertIn("Ctrl+Alt+M", spec["description"])
        self.assertIn("muse-voice-toggle.ps1", spec["description"])
        keys = [step.get("key") for step in spec["steps"] if step.get("type") == "key"]
        self.assertEqual(keys, ["ctrl+alt+m"])
        data = json.loads(MACROS_EXAMPLE.read_text(encoding="utf-8"))
        self.assertIn("muse-voice-toggle", data["macros"])

    def test_docs_document_the_tray_hotkey(self):
        for path in (HUB_README, HUB_AGENTS, CONTROL_README, PLATFORM_README):
            text = path.read_text(encoding="utf-8")
            self.assertIn("Ctrl+Alt+M", text, path.name)
        agents = HUB_AGENTS.read_text(encoding="utf-8")
        for token in ("Invoke-MuseVoiceToggle", "TrayHotkeyForm", "muse-voice-skip", "muse-voice-done"):
            self.assertIn(token, agents)
        self.assertNotIn("전역 단축키 연결은 후속", HUB_README.read_text(encoding="utf-8"))
        self.assertNotIn("전역 단축키 연결은 후속", CONTROL_README.read_text(encoding="utf-8"))

    def test_tray_ps1_bom_crlf_and_hooks_accept(self):
        raw = TRAY.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "tray-status.ps1 must keep UTF-8 BOM")
        text = raw[3:].decode("utf-8")
        self.assertEqual(text.count("\r\n"), text.count("\n"), "every newline must be CRLF")
        import subprocess

        rel = str(TRAY.relative_to(REPO_ROOT))
        for hook in (".githooks/check-headless.sh", ".githooks/check-silent-log.sh"):
            result = subprocess.run(["sh", hook, rel], cwd=REPO_ROOT,
                                    capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, f"{hook} failed:\n{result.stdout}\n{result.stderr}")
        headless = subprocess.run(["sh", ".githooks/check-headless.sh", rel], cwd=REPO_ROOT,
                                  capture_output=True, text=True, check=False)
        self.assertNotIn("headless-warning", headless.stdout + headless.stderr)


if __name__ == "__main__":
    unittest.main()
