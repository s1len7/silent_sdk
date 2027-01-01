"""유튜브 자동 재개 감시(youtube/youtube-auto-resume.ps1) 분리·팝업 회귀 테스트.

- 분리: 이어서 시청 팝업 해제와 비활성 탭 광고 일시정지 자동 재개가
  youtube-auto-resume.ps1로 독립하고, 공용 도우미는 youtube-common.ps1에만 있다.
- 팝업 문구·확인 버튼 판정: 한국어("동영상이 일시중지되었습니다", "이어서 시청하시겠어요?")와
  영어("Video paused", "Continue watching", "Are you still watching") 문구를 받아들이고,
  확인 버튼은 예/Yes만 누른다(아니요/No는 제외).
- 해제 순서: SMTC TryPlayAsync() 우선 → 재생 미재개 + 유튜브 창이 전면일 때만
  예/Yes 버튼 InvokePattern 클릭 → 배경 창이면 background-skipped로 기록하고 누르지 않는다.
- 시도 경로 로그(path=smtc-resumed · path=dialog-clicked · path=background-skipped ·
  path=dialog-not-found), -Diagnose 읽기 전용, -Once, 싱글톤 파일 잠금.
- 설정: youtube.autoResume가 우선이고 예전 youtube.resumePrompt 키로의 전환 호환 폴백.
- 트레이: 부팅 자동 시작과 Job Object(Register-ChildProcess) 종료 관리, 트레이 메뉴 토글 없음,
  tray-config.json services의 youtube-auto-resume 등록.
"""
import json
import re
import unittest
from pathlib import Path

HUB = Path(__file__).resolve().parents[1]
YOUTUBE = HUB / "youtube"
SCRIPT_PATH = YOUTUBE / "youtube-auto-resume.ps1"
AD_SKIP_PATH = YOUTUBE / "youtube-ad-skip.ps1"
COMMON_PATH = YOUTUBE / "youtube-common.ps1"
README = YOUTUBE / "README.md"
HUB_README = HUB / "README.md"
TESTS_README = HUB / "tests" / "README.md"
GITIGNORE = YOUTUBE / ".gitignore"
TRAY = HUB / "platform-windows" / "tray-status.ps1"
CONFIG = HUB / "tray-config.json"
RULES = HUB.parents[1] / "docs" / "agent" / "rules" / "device-and-setup.md"


def read_bytes(path):
    return Path(path).read_bytes()


def read(path):
    return read_bytes(path).decode("utf-8-sig").replace("\r\n", "\n")


def extract_pattern(script, variable):
    match = re.search(r"\$" + re.escape(variable) + r" = '([^']*)'", script)
    if match is None:
        raise AssertionError(f"${variable} pattern not found")
    return match.group(1)


def function_body(script, name):
    marker = f"function {name} {{"
    start = script.index(marker)
    return script[start:].split("\n}\n", 1)[0] + "\n}\n"


class AutoResumeScriptBasicsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = read(SCRIPT_PATH)
        cls.common = read(COMMON_PATH)

    def test_script_is_new_utf8_bom_crlf_file(self):
        self.assertTrue(SCRIPT_PATH.is_file())
        raw = read_bytes(SCRIPT_PATH)
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))

    def test_dot_sources_silent_log_and_common(self):
        self.assertIn(". (Join-Path $repoRoot 'tools\\silent-log\\silent-log.ps1')", self.script)
        self.assertIn(". (Join-Path $scriptDir 'youtube-common.ps1')", self.script)
        self.assertIn("$logDir = Join-Path $repoRoot 'tmp\\logs'", self.script)
        self.assertIn("if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }", self.script)
        self.assertIn("$logPath = Join-Path $logDir 'youtube-auto-resume.log'", self.script)
        self.assertNotIn("$scriptDir 'youtube-auto-resume.log'", self.script)
        self.assertIn("$script:watcherLogPath = $logPath", self.script)

    def test_parameters_once_and_diagnose(self):
        self.assertIn("[switch]$Once", self.script)
        self.assertIn("[switch]$Diagnose", self.script)
        self.assertIn("[string]$ConfigPath = ''", self.script)

    def test_lock_is_file_lock_and_skipped_for_once_and_diagnose(self):
        self.assertIn("if (-not $Once -and -not $Diagnose) {", self.script)
        self.assertIn("$script:lock = Enter-YouTubeWatcherLock (Join-Path $scriptDir 'youtube-auto-resume.lock')", self.script)
        self.assertIn("if ($null -eq $script:lock) {", self.script)
        self.assertNotIn("Mutex", self.script)


class ResumePromptTextAndButtonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = read(SCRIPT_PATH)
        cls.pattern = extract_pattern(cls.script, "resumeTextPattern")
        cls.regex = re.compile(cls.pattern, re.IGNORECASE)
        cls.confirm_pattern = extract_pattern(cls.script, "resumeConfirmNamePattern")
        cls.confirm_regex = re.compile(cls.confirm_pattern, re.IGNORECASE)

    def assertPromptText(self, expected, text):
        self.assertEqual(bool(self.regex.search(text)), expected, text)

    def assertConfirmButton(self, expected, name):
        self.assertEqual(bool(self.confirm_regex.match(name)), expected, name)

    def test_korean_prompt_texts_match(self):
        for text in (
            "동영상이 일시중지되었습니다. 이어서 시청하시겠어요?",
            "동영상이 일시중지되었습니다.",
            "이어서 시청하시겠어요?",
            "동영상이 일시중지되었습니다",
        ):
            with self.subTest(text=text):
                self.assertPromptText(True, text)

    def test_english_prompt_texts_match(self):
        for text in (
            "Video paused. Continue watching?",
            "Video paused",
            "Continue watching?",
            "Continue watching",
            "Are you still watching?",
        ):
            with self.subTest(text=text):
                self.assertPromptText(True, text)

    def test_unrelated_texts_do_not_match(self):
        for text in (
            "Pause (k)",
            "Next video",
            "Settings",
            "구독",
            "동영상",
            "",
        ):
            with self.subTest(text=text):
                self.assertPromptText(False, text)

    def test_confirm_button_accepts_only_yes(self):
        for name in ("예", "Yes", "yes", " 예 "):
            with self.subTest(name=name):
                self.assertConfirmButton(True, name)
        for name in ("아니요", "아니오", "No", "No thanks", "예약", "Yesterday", "Yes, later", ""):
            with self.subTest(name=name):
                self.assertConfirmButton(False, name)

    def test_confirm_button_name_predicate_is_wired(self):
        self.assertIn("function Test-ResumeConfirmButtonName", self.script)
        self.assertIn("if ([string]$cand.Current.Name -notmatch $resumeConfirmNamePattern) { continue }", self.script)
        self.assertIn("if (-not $cand.Current.IsEnabled) { continue }", self.script)


class ResumeStrategyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = read(SCRIPT_PATH)
        cls.common = read(COMMON_PATH)
        cls.prompt_body = function_body(cls.script, "Invoke-ResumePrompt")
        cls.play_body = function_body(cls.script, "Invoke-ResumePlay")

    def test_smtc_play_is_tried_before_dialog_click(self):
        play_pos = self.prompt_body.index("Invoke-ResumePlay")
        foreground_pos = self.prompt_body.index("if (-not $IsForeground)")
        button_pos = self.prompt_body.index("Find-ResumeConfirmButton")
        click_pos = self.prompt_body.index("$invoke.Invoke()")
        self.assertLess(play_pos, foreground_pos)
        self.assertLess(foreground_pos, button_pos)
        self.assertLess(button_pos, click_pos)

    def test_smtc_resumed_short_circuits_and_logs_path(self):
        resumed_pos = self.prompt_body.index("if ($play.Resumed) {")
        self.assertLess(resumed_pos, self.prompt_body.index("Find-ResumeConfirmButton"))
        self.assertIn("path=smtc-resumed", self.prompt_body)
        block = self.prompt_body.split("if ($play.Resumed) {", 1)[1].split("if (-not $IsForeground)", 1)[0]
        self.assertIn("return $true", block)

    def test_background_window_is_never_clicked(self):
        block = self.prompt_body.split("if (-not $IsForeground) {", 1)[1].split("$btn = Find-ResumeConfirmButton", 1)[0]
        self.assertIn("path=background-skipped", block)
        self.assertIn("return $false", block)
        self.assertNotIn("Invoke()", block)
        self.assertNotIn("GetCurrentPattern", block)
        self.assertNotIn("Find-ResumeConfirmButton", block)

    def test_dialog_click_uses_invoke_pattern_and_logs_path(self):
        block = self.prompt_body.split("if (-not $btn) {", 1)[1]
        self.assertIn("path=dialog-not-found", self.prompt_body)
        self.assertIn("$invoke = $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)", block)
        self.assertIn("$invoke.Invoke()", block)
        self.assertIn("path=dialog-clicked", block)
        self.assertIn("path=dialog-click-failed", self.prompt_body)
        self.assertIn("Write-ResumePromptLog", block)

    def test_resume_play_requires_playing_status_after_try(self):
        self.assertIn("$Media.Session.TryPlayAsync()", self.play_body)
        self.assertIn("$after = \"$($Media.Session.GetPlaybackInfo().PlaybackStatus)\"", self.play_body)
        self.assertIn("Resumed = ($after -eq 'Playing')", self.play_body)
        self.assertIn("status=$($Media.Status)->$after", self.play_body)
        self.assertIn("play-result=$played", self.play_body)

    def test_prompt_scan_runs_at_retry_interval(self):
        once_body = function_body(self.script, "Invoke-AutoResumeOnce")
        self.assertIn("$script:lastPromptCheck", once_body)
        self.assertIn("-lt $cfg.retrySeconds", once_body)
        self.assertIn("Get-ResumePromptText -Window $win", once_body)
        self.assertIn("Invoke-ResumePrompt -Window $win -PromptText $promptText -IsForeground $isForeground -WindowTitle $winTitle", once_body)
        self.assertIn("$script:lastPromptLog = ''", once_body)

    def test_no_focus_steal_or_input_injection(self):
        for token in (
            "SetForegroundWindow",
            "SetFocus",
            "ShowWindow",
            "BringWindowToTop",
            "AppActivate",
            "SendKeys",
            "SendInput",
            "mouse_event",
            "keybd_event",
            "Cursor.Position",
        ):
            with self.subTest(token=token):
                self.assertNotIn(token, self.script)
                self.assertNotIn(token, self.common)

    def test_repeated_status_logs_are_deduplicated(self):
        # 같은 결과를 폴링·재시도마다 반복 기록하지 않는다.
        self.assertIn("if ($script:lastPromptLog -eq $Msg) { return }", self.script)
        self.assertIn("if ($script:lastWindowLog -eq $key) { return }", self.common)
        ad_body = function_body(self.script, "Invoke-AdPausedResume")
        self.assertIn("if ($script:lastAdPausedLog -ne $msg) {", ad_body)
        self.assertIn("$script:lastAdPausedLog = if ($play.Resumed) { '' } else { $msg }", ad_body)
        self.assertIn("$script:lastAdPausedLog = ''", ad_body)

    def test_prompt_absent_clears_last_log(self):
        once_body = function_body(self.script, "Invoke-AutoResumeOnce")
        block = once_body.split("if (-not $promptText) {", 1)[1].split("}", 1)[0]
        self.assertIn("$script:lastPromptLog = ''", block)


class AutoResumeConfigTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = read(SCRIPT_PATH)
        cls.config_body = function_body(cls.script, "Get-AutoResumeConfig")

    def test_reads_auto_resume_with_legacy_resume_prompt_fallback(self):
        self.assertIn("$auto = $json.youtube.autoResume", self.config_body)
        self.assertIn("$legacy = $json.youtube.resumePrompt", self.config_body)
        self.assertIn("$value = Get-AutoResumeSetting $auto $legacy 'enabled'", self.config_body)
        self.assertIn("$value = Get-AutoResumeSetting $auto $legacy 'retrySeconds'", self.config_body)
        self.assertIn("$value = Get-AutoResumeSetting $auto $legacy 'adMaxDurationSeconds'", self.config_body)
        self.assertIn("$value = Get-AutoResumeSetting $auto $legacy 'adTitlePatterns'", self.config_body)
        self.assertIn("$auto.pollSeconds", self.config_body)
        self.assertIn("$cfg.pollSeconds = [Math]::Max(1, [int]$auto.pollSeconds)", self.config_body)

    def test_setting_helper_prefers_primary_then_legacy(self):
        body = function_body(self.script, "Get-AutoResumeSetting")
        self.assertIn("if ($null -ne $Primary -and $null -ne $Primary.$Name) { return $Primary.$Name }", body)
        self.assertIn("if ($null -ne $Legacy -and $null -ne $Legacy.$Name) { return $Legacy.$Name }", body)
        self.assertLess(body.index("$Primary.$Name"), body.index("$Legacy.$Name"))

    def test_defaults_keep_previous_resume_behavior(self):
        for needle in (
            "enabled = $true",
            "pollSeconds = 1",
            "retrySeconds = 10",
            "adMaxDurationSeconds = 180",
            "adTitlePatterns = @('\\b\\d+s\\b.*\\b\\d{3,4}x\\d{3,4}\\b')",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.config_body)

    def test_disabled_config_skips_actions(self):
        once_body = function_body(self.script, "Invoke-AutoResumeOnce")
        self.assertIn("if (-not $cfg.enabled) { return 0 }", once_body)

    def test_uses_shared_tray_config_cache(self):
        self.assertIn("$json = Read-TrayConfigCached $ConfigPath", self.config_body)


class AdPausedResumeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = read(SCRIPT_PATH)

    def test_inactive_tab_ad_pause_resume_moved_here(self):
        self.assertIn("function Invoke-AdPausedResume", self.script)
        self.assertIn("function Test-AdTitle", self.script)
        body = function_body(self.script, "Invoke-AdPausedResume")
        self.assertIn("$media.Status -ne 'Paused'", body)
        self.assertIn("Test-AdTitle -media $media -cfg $cfg -mainTitle $script:mainTitle", body)
        self.assertIn("Invoke-ResumePlay $media", body)
        self.assertIn("youtube ad paused: path=$path", body)
        once_body = function_body(self.script, "Invoke-AutoResumeOnce")
        self.assertIn("Invoke-AdPausedResume $cfg", once_body)
        self.assertIn("$script:mainTitle = $media.Title", body)

    def test_ad_title_requires_short_or_ad_creative_title(self):
        body = function_body(self.script, "Test-AdTitle")
        self.assertIn("$media.DurationSeconds -gt $cfg.adMaxDurationSeconds", body)
        self.assertIn("if ($mainTitle -and $media.Title -eq $mainTitle) { return $false }", body)
        self.assertIn("foreach ($pattern in @($cfg.adTitlePatterns))", body)


class DiagnoseAndLogsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = read(SCRIPT_PATH)
        cls.diagnose = cls.script.split("function Invoke-AutoResumeDiagnose {", 1)[1].split("\nif ($Diagnose) {", 1)[0]

    def test_diagnose_is_read_only(self):
        for forbidden in (
            ".Invoke()",
            "GetCurrentPattern",
            "TryPlayAsync",
            "Invoke-ResumePrompt",
            "Invoke-ResumePlay",
            "Invoke-AutoResumeOnce",
            "Enter-YouTubeWatcherLock",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.diagnose)
        for needle in (
            "ListVisibleTitles",
            "Get-YouTubeWindow",
            "Get-ResumePromptText -Window $ytWin",
            "Test-ResumeConfirmButtonName",
            "Get-ChromeMediaSession",
            "resume prompt:",
            "foreground=$winForeground",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.diagnose)

    def test_log_records_attempt_paths(self):
        for needle in (
            "path=smtc-resumed",
            "path=dialog-clicked",
            "path=background-skipped",
            "path=dialog-not-found",
            "path=dialog-click-failed",
            "youtube auto-resume watcher started enabled=",
            "youtube resume prompt:",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.script)

    def test_once_and_main_loop_wiring(self):
        self.assertIn("$n = Invoke-AutoResumeOnce", self.script)
        self.assertIn("youtube auto-resume once: actions=$n", self.script)
        self.assertIn("while ($true) {", self.script)
        self.assertIn("try { [void](Invoke-AutoResumeOnce $cfg) } catch { Write-YouTubeWatcherLog \"auto-resume error=", self.script)


class TrayAndConfigWiringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tray = read(TRAY)
        cls.config = json.loads(read(CONFIG))
        cls.readme = read(README)
        cls.hub_readme = read(HUB_README)
        cls.tests_readme = read(TESTS_README)

    def test_tray_starts_watcher_with_config_path(self):
        self.assertIn("$autoResumeScript = Join-Path $coreDir 'youtube\\youtube-auto-resume.ps1'", self.tray)
        self.assertIn("'-File', $autoResumeScript, '-ConfigPath', $configPath", self.tray)
        self.assertIn("Start-Process conhost.exe -PassThru -ArgumentList '--headless', 'powershell.exe',", self.tray)

    def test_tray_registers_child_process_for_job_object_cleanup(self):
        self.assertIn("Register-ChildProcess -Proc $script:autoResumeProc -Label 'youtube-auto-resume'", self.tray)
        self.assertIn("function Register-ChildProcess", self.tray)
        self.assertIn("AssignProcessToJobObject", self.tray)

    def test_tray_autostarts_and_stops_watcher(self):
        self.assertIn(
            "if ($null -ne $bootCfg -and $null -ne $bootCfg.youtube -and (Test-YouTubeAutoResumeEnabled $bootCfg.youtube)) {\n"
            "    Start-AutoResumeWatcher\n"
            "}",
            self.tray,
        )
        self.assertIn("function Start-AutoResumeWatcher {", self.tray)
        self.assertIn("function Stop-AutoResumeWatcher {", self.tray)
        self.assertGreaterEqual(self.tray.count("Stop-AutoResumeWatcher"), 3)  # 정의 + 재시작 + 종료

    def test_tray_boot_check_has_legacy_fallback(self):
        body = function_body(self.tray, "Test-YouTubeAutoResumeEnabled")
        self.assertIn("$YouTubeCfg.autoResume.enabled", body)
        self.assertIn("$YouTubeCfg.resumePrompt.enabled", body)
        self.assertLess(body.index("$YouTubeCfg.autoResume.enabled"), body.index("$YouTubeCfg.resumePrompt.enabled"))

    def test_tray_menu_has_no_auto_resume_toggle(self):
        for needle in ("YouTube 자동 재개", "$autoResumeItem", "Start-AutoResumeWatcher }"):
            with self.subTest(needle=needle):
                self.assertNotIn(needle, self.tray)

    def test_config_enables_auto_resume(self):
        youtube = self.config.get("youtube", {})
        auto = youtube.get("autoResume", {})
        self.assertIsInstance(auto.get("enabled"), bool)
        self.assertGreaterEqual(int(auto.get("pollSeconds", 0)), 1)
        self.assertGreaterEqual(int(auto.get("retrySeconds", 0)), 1)
        self.assertGreaterEqual(int(auto.get("adMaxDurationSeconds", 0)), 1)
        self.assertIsInstance(auto.get("adTitlePatterns"), list)
        self.assertGreater(len(auto.get("adTitlePatterns", [])), 0)
        # 정본 설정은 autoResume만 쓰고 구 resumePrompt 키는 남기지 않는다.
        self.assertNotIn("resumePrompt", youtube)

    def test_services_list_registers_auto_resume_watcher(self):
        services = self.config.get("services", [])
        entry = next((s for s in services if s.get("name") == "youtube-auto-resume"), None)
        self.assertIsNotNone(entry)
        self.assertEqual(entry.get("match"), "youtube-auto-resume.ps1")
        self.assertEqual(entry.get("process"), "powershell")
        self.assertEqual(entry.get("source"), "tools/silent-hub/youtube")
        ad_skip = next((s for s in services if s.get("name") == "youtube-ad-skip"), None)
        self.assertIsNotNone(ad_skip)
        self.assertEqual(ad_skip.get("match"), "youtube-ad-skip.ps1")

    def test_gitignore_ignores_lock(self):
        self.assertIn("youtube-auto-resume.lock", read(GITIGNORE))

    def test_docs_document_module_config_and_diagnostics(self):
        for needle in (
            "youtube-common.ps1",
            "youtube-auto-resume.ps1",
            "youtube.autoResume",
            "youtube.resumePrompt",
            "path=smtc-resumed",
            "path=dialog-clicked",
            "path=background-skipped",
            "youtube-auto-resume.ps1 -Diagnose",
            "tmp/logs/youtube-ad-skip.log",
            "tmp/logs/youtube-auto-resume.log",
            "예",
            "Yes",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.readme)
        for needle in ("youtube.autoResume.enabled", "youtube-auto-resume.ps1", "youtube-auto-resume"):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.hub_readme)
        self.assertIn("test_youtube_auto_resume.py", self.tests_readme)

    def test_watcher_loop_is_documented_as_intentional_exemption(self):
        rules = read(RULES)
        self.assertIn("tools/silent-hub/youtube/youtube-auto-resume.ps1", rules)


if __name__ == "__main__":
    unittest.main()
