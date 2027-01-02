"""Static regression tests for the Muse voice toggle macro helper.

The script is Windows-only (UIAutomation + Win32), so these tests inspect the
PowerShell source, the shared profile, the macro example config, and the docs
without running PowerShell or touching a desktop session.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

HUB_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = HUB_DIR.parent.parent
if str(HUB_DIR) not in sys.path:
    sys.path.insert(0, str(HUB_DIR))

import macros  # noqa: E402

SCRIPT_PATH = HUB_DIR / "control-chat-ui" / "muse-voice-toggle.ps1"
PROFILE_PATH = HUB_DIR / "control-chat-ui" / "profiles" / "muse.json"
CONTROL_README = HUB_DIR / "control-chat-ui" / "README.md"
HUB_README = HUB_DIR / "README.md"
HUB_AGENTS = HUB_DIR / "AGENTS.md"
MACROS_EXAMPLE = HUB_DIR / "macros.example.json"


def _read_script() -> str:
    raw = SCRIPT_PATH.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.decode("utf-8").replace("\r\n", "\n")


SCRIPT = _read_script()


def _function_body(name: str) -> str:
    match = re.search(r"(?m)^function\s+" + re.escape(name) + r"\s*\{", SCRIPT)
    if not match:
        raise AssertionError(f"function not found in script: {name}")
    start = match.start()
    end = SCRIPT.find("\n}\n", start)
    if end == -1:
        raise AssertionError(f"function end not found in script: {name}")
    return SCRIPT[start:end]


class MuseVoiceToggleStaticTests(unittest.TestCase):
    def test_script_is_utf8_bom_and_crlf(self) -> None:
        raw = SCRIPT_PATH.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "script must start with UTF-8 BOM")
        self.assertNotIn(b"\n\n", raw.replace(b"\r\n", b"")[1:], "bare LF found")
        without_crlf = raw.replace(b"\r\n", b"")
        self.assertNotIn(b"\n", without_crlf, "every newline must be CRLF")
        self.assertNotIn(b"\r", without_crlf, "stray CR found")
        raw[3:].decode("utf-8")

    def test_actions_and_parameters(self) -> None:
        self.assertIn("[ValidateSet('toggle', 'start', 'stop', 'inspect', 'status')]", SCRIPT)
        self.assertIn("[string]$Action = 'toggle'", SCRIPT)
        self.assertIn("[string]$ConfigPath = ''", SCRIPT)
        self.assertIn("[string]$StatePath = ''", SCRIPT)
        self.assertIn("[string]$ProfilePath = ''", SCRIPT)

    def test_state_file_path_atomic_write_and_default_ttl(self) -> None:
        self.assertIn("muse-voice-state.json", SCRIPT)
        self.assertIn("stateTtlSeconds = 120", SCRIPT)
        body = _function_body("Write-MuseVoiceState")
        self.assertIn("[System.IO.File]::WriteAllText($tmp, $json", body)
        self.assertIn('$tmp = "$Path.$PID.tmp"', body)
        self.assertIn("Move-Item -LiteralPath $tmp -Destination $Path -Force", body)
        self.assertIn("ConvertTo-Json -Depth 4", body)

    def test_toggle_state_transitions_idle_recording_idle(self) -> None:
        start_body = _function_body("Invoke-MuseVoiceStart")
        self.assertIn("Write-MuseVoiceState -Path $StateFile -State 'recording'", start_body)
        self.assertIn("$script:RecoveryState = 'recording'", start_body)
        self.assertIn("Invoke-MuseWindowShow -Proc $proc -Center", start_body)
        self.assertIn("Wait-MuseMicButton", start_body)
        self.assertIn("Invoke-MuseButtonClick -Element $micButton -Label 'mic button'", start_body)

        stop_body = _function_body("Invoke-MuseVoiceStop")
        self.assertIn("Wait-MuseStopButton", stop_body)
        self.assertIn("Invoke-MuseButtonClick -Element $stopButton -Label 'stop button'", stop_body)
        self.assertIn("Wait-MuseSendButtonReady", stop_body)
        self.assertIn("Invoke-MuseButtonClick -Element $sendButton -Label 'send button'", stop_body)
        self.assertIn("Write-MuseVoiceState -Path $StateFile -State 'idle'", stop_body)
        # After the stop click lands, a later failure must recover to idle (recording already ended).
        stop_click = stop_body.index("Invoke-MuseButtonClick -Element $stopButton")
        recover_idle = stop_body.index("$script:RecoveryState = 'idle'", stop_click)
        send_wait = stop_body.index("Wait-MuseSendButtonReady", stop_click)
        self.assertLess(recover_idle, send_wait)

        main_flow = SCRIPT[SCRIPT.index("$configFile = if ($ConfigPath)"):]
        self.assertIn("if ($effective.state -eq 'recording') {", main_flow)
        self.assertIn("$message = Invoke-MuseVoiceStop", main_flow)
        self.assertIn("$message = Invoke-MuseVoiceStart", main_flow)

    def test_stale_recording_state_expires(self) -> None:
        body = _function_body("Get-EffectiveMuseVoiceState")
        self.assertIn("if ($State.state -ne 'recording')", body)
        self.assertIn("[int64]$State.updatedAt -le 0 -or $age -gt [int64]$Config.stateTtlSeconds", body)
        self.assertIn("expired = $true", body)
        self.assertIn("state = 'idle'", body)
        self.assertIn("'stale recording state expired'", SCRIPT)

    def test_mic_candidates_and_no_guess_on_zero_or_multiple(self) -> None:
        for token in ("mic", "마이크", "voice", "음성", "record", "녹음"):
            self.assertIn(token, SCRIPT, f"mic candidate token missing: {token}")
        self.assertIn("$script:MicCandidatePattern = '(?i)(mic|마이크|voice|음성|record|녹음)'", SCRIPT)

        body = _function_body("Resolve-MicButton")
        self.assertIn("if ($hits.Count -eq 1) { return $hits[0] }", body)
        self.assertIn("if ($candidates.Count -eq 1) { return $candidates[0] }", body)
        self.assertIn("ambiguous", body)
        self.assertIn("-Action inspect", body)
        # Never pick the first of several candidates or click when zero matched.
        self.assertNotIn("Select-Object -First", body)
        self.assertNotIn("Select-Object -Last", body)
        self.assertIn("if ($AllowMissing) { return $null }", body)
        self.assertIn("micButton selector matched 0 visible buttons", body)
        self.assertIn("candidate buttons matched", body)

    def test_stop_selector_or_reclick_mic_option(self) -> None:
        body = _function_body("Resolve-MuseStopButton")
        self.assertIn("$Config.stopButton", body)
        self.assertIn("if ($Config.stopReclickMic)", body)
        self.assertIn("Resolve-MicButton -ButtonList $ButtonList -Config $Config -AllowMissing:$AllowMissing", body)
        self.assertIn("stopReclickMic", SCRIPT)
        self.assertIn("stop button is ambiguous", body)
        self.assertIn("stopButton is not configured", body)
        self.assertIn("-Action inspect", body)

    def test_send_button_defaults_to_trailing_automation_id(self) -> None:
        self.assertIn("sendButton = @{ automation_id_regex = '^trailing$'; name_regex = ''; help_text_regex = '' }", SCRIPT)
        self.assertIn("legacy_focus.ps1", SCRIPT)
        body = _function_body("Wait-MuseSendButtonReady")
        self.assertIn("if ($hits.Count -eq 1)", body)
        self.assertIn("if ($hits[0].Current.IsEnabled) { return $hits[0] }", body)
        self.assertIn("send button is ambiguous", body)
        self.assertIn("send button not ready within", body)
        self.assertIn("Start-Sleep -Milliseconds $Config.pollIntervalMs", body)

    def test_selector_matching_fields_and_validation(self) -> None:
        body = _function_body("ConvertTo-SelectorSpec")
        for field in ("automation_id_regex", "name_regex", "help_text_regex"):
            self.assertIn(field, body)
        self.assertIn("[regex]::new($text)", body)
        self.assertIn("must set at least one of automation_id_regex, name_regex, help_text_regex", body)

    def test_inspect_prints_button_table_with_required_columns(self) -> None:
        body = _function_body("Show-MuseVoiceInspect")
        self.assertIn("ControlType.Button", _function_body("Get-MuseVisibleButtonList"))
        self.assertIn("AutomationId = $aid", body)
        self.assertIn("Name = $name", body)
        self.assertIn("HelpText = $help", body)
        self.assertIn("BoundingRectangle = ", body)
        self.assertIn("Format-Table -Property @('AutomationId', 'Name', 'HelpText', 'BoundingRectangle', 'Enabled', 'Match') -AutoSize", body)
        self.assertIn("Out-String -Width 4096", body)
        self.assertIn("mic-candidate", body)
        self.assertIn("Muse window is not running", body)

    def test_webview2_uia_tree_is_read_like_control_chat_ui(self) -> None:
        body = _function_body("Get-MuseElementList")
        self.assertIn("Chrome_RenderWidgetHostHWND|Chrome_WidgetWin|WebView", body)
        self.assertIn("0x003D", body)
        self.assertIn("msedgewebview2.exe", body)
        self.assertIn("GetRenderHostsByPid", body)
        self.assertIn("$Prof.webview2", body)

    def test_window_restore_center_primary_working_area_and_foreground(self) -> None:
        center_body = _function_body("Invoke-MuseWindowCenter")
        self.assertIn("[MuseVoice.Win32]::IsZoomed($Hwnd)", center_body)
        self.assertIn("[System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea", center_body)
        self.assertIn("[void][MuseVoice.Win32]::SetWindowPos($Hwnd, [IntPtr]::Zero, $x, $y, $winW, $winH, 0x0014)", center_body)
        self.assertIn("center skipped (maximized)", center_body)
        show_body = _function_body("Invoke-MuseWindowShow")
        self.assertIn("[void][MuseVoice.Win32]::ShowWindow($hwnd, 9)", show_body)
        self.assertIn("[MuseVoice.Win32]::SetForegroundWindow($hwnd)", show_body)
        self.assertIn("[MuseVoice.Win32]::ForceForeground($hwnd)", show_body)
        self.assertIn("AttachThreadInput", SCRIPT)
        self.assertIn("BringWindowToTop", SCRIPT)

    def test_launch_uses_profile_and_shell_appsfolder(self) -> None:
        self.assertIn("profiles\\muse.json", SCRIPT)
        body = _function_body("Resolve-MuseLaunchTarget")
        self.assertIn("$Prof.launch_uri", body)
        self.assertIn("$Prof.package_name", body)
        self.assertIn("Get-AppxPackage -Name $pkgName", body)
        self.assertIn("Get-AppxPackageManifest -Package $pkg.PackageFullName", body)
        self.assertIn('return "shell:AppsFolder\\$($pkg.PackageFamilyName)!$appId"', body)
        launch_body = _function_body("Invoke-MuseLaunch")
        self.assertIn("Start-Process -FilePath $target", launch_body)
        self.assertIn("windowWaitTimeoutMs", launch_body)

    def test_reuses_shared_profile_log_and_hub_errors(self) -> None:
        self.assertIn("..\\..\\silent-log\\silent-log.ps1", SCRIPT)
        self.assertIn("Write-LogConsole", SCRIPT)
        self.assertIn("Write-LogfmtFile", SCRIPT)
        self.assertIn("..\\hub-errors.ps1", SCRIPT)
        self.assertIn("Write-HubError -Source $script:LogModule", SCRIPT)
        self.assertIn("Clear-HubError -Source $script:LogModule", SCRIPT)
        self.assertIn("Get-MuseVoiceConfig", SCRIPT)
        self.assertIn("muse-voice-config.json", SCRIPT)

    def test_failure_recovery_records_error_and_restores_state(self) -> None:
        catch_block = SCRIPT[SCRIPT.index("} catch {"):]
        self.assertIn("Write-MuseVoiceState -Path $stateFile -State $script:RecoveryState", catch_block)
        self.assertIn("-LastAction $Action -LastError $errorMessage", catch_block)
        self.assertIn("Write-HubError -Source $script:LogModule -Message $errorMessage", catch_block)
        self.assertIn('exit $exitCode', SCRIPT)
        self.assertIn("Local\\silent-hub-muse-voice-toggle", SCRIPT)

    def test_status_action_reports_state_without_touching_window(self) -> None:
        status_block = SCRIPT[SCRIPT.index("if ($Action -eq 'status') {"):]
        self.assertIn("state = $effective.state", status_block)
        self.assertIn("expired = $effective.expired", status_block)
        self.assertIn("statePath = $stateFile", status_block)
        self.assertIn("ConvertTo-Json -Depth 4", status_block)
        self.assertIn("$Action -eq 'status'", SCRIPT)

    def test_no_secrets_or_personal_values(self) -> None:
        for text in (SCRIPT, MACROS_EXAMPLE.read_text(encoding="utf-8")):
            for bad in ("ghp_", "gho_", "sk-", "Bearer ", "hyeongil", "C:\\Users\\", "/Users/"):
                self.assertNotIn(bad, text)

    def test_hooks_accept_script(self) -> None:
        for hook in (".githooks/check-headless.sh", ".githooks/check-silent-log.sh"):
            result = subprocess.run(
                ["sh", hook, str(SCRIPT_PATH.relative_to(REPO_ROOT))],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, f"{hook} failed:\n{result.stdout}\n{result.stderr}")
        headless = subprocess.run(
            ["sh", ".githooks/check-headless.sh", str(SCRIPT_PATH.relative_to(REPO_ROOT))],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotIn("headless-warning", headless.stdout + headless.stderr)


class MuseVoiceToggleConfigTests(unittest.TestCase):
    def test_macros_example_registers_muse_voice_toggle_without_breaking_contract(self) -> None:
        loaded = macros.load_macros(MACROS_EXAMPLE)
        self.assertIn("muse-voice-toggle", loaded)
        self.assertIn("example-site-login", loaded)
        self.assertIn("example-env-login", loaded)
        self.assertIn("voice-enter", loaded)
        spec = loaded["muse-voice-toggle"]
        self.assertIn("muse-voice-toggle.ps1", spec["description"])
        self.assertTrue(spec["steps"])
        for step in spec["steps"]:
            self.assertIn(step["type"], macros.ALLOWED_STEP_TYPES)

    def test_example_json_is_valid_json(self) -> None:
        data = json.loads(MACROS_EXAMPLE.read_text(encoding="utf-8"))
        self.assertIn("macros", data)
        self.assertIn("muse-voice-toggle", data["macros"])

    def test_muse_profile_contract_unchanged(self) -> None:
        prof = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(prof["name"], "muse")
        self.assertEqual(prof["package_name"], "Facebook.Muse")
        self.assertTrue(prof["webview2"])
        self.assertEqual(prof["voice_button"]["name_regex"], "^메시지 받아쓰기$")
        self.assertIn("trailing", prof["send_button"]["automation_id_regex"])


class MuseVoiceToggleDocsTests(unittest.TestCase):
    def test_control_chat_ui_readme_documents_script_actions_state_and_config(self) -> None:
        text = CONTROL_README.read_text(encoding="utf-8")
        for token in (
            "muse-voice-toggle.ps1",
            "-Action toggle",
            "-Action start",
            "-Action stop",
            "-Action inspect",
            "-Action status",
            "muse-voice-state.json",
            "muse-voice-config.json",
            "micButton",
            "stopButton",
            "stopReclickMic",
            "sendButton",
            "trailing",
            "automation_id_regex",
            "name_regex",
            "help_text_regex",
            "stateTtlSeconds",
        ):
            self.assertIn(token, text)
        self.assertIn("-Action inspect", text)

    def test_hub_readme_and_agents_mention_macro(self) -> None:
        readme = HUB_README.read_text(encoding="utf-8")
        agents = HUB_AGENTS.read_text(encoding="utf-8")
        self.assertIn("muse-voice-toggle.ps1", readme)
        self.assertIn("muse-voice-toggle.ps1", agents)
        self.assertIn("muse-voice-state.json", agents)
        self.assertIn("-Action inspect", agents)
        self.assertIn("tray-status.ps1", agents)


if __name__ == "__main__":
    unittest.main()
