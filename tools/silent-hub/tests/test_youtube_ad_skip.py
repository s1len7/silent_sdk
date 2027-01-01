"""유튜브 광고 스킵 감시(youtube/youtube-ad-skip.ps1) 회귀 테스트.

- 창 제목 판정: 일반 Chrome 탭 창("... - Google Chrome", "... - Chrome")과
  Chrome --app= 위젯 창("YouTube", "<영상 제목> - YouTube")을 모두 유튜브 창으로
  인정하고, YouTube Studio·YouTube Music·검색 결과 같은 다른 제목은 제외한다.
  판정 규칙은 공용 youtube/youtube-common.ps1 한 곳에 있고 두 감시 프로그램이
  dot-source로 함께 쓴다.
- 건너뛰기 버튼 이름 판정: 한국어·영어 이름과 "Skip in 3" 카운트다운을 받아들이고
  "Skip navigation" 같은 다른 버튼은 제외한다. 빠른 UIA 조건에 쓰는 이름 목록도
  같은 규칙을 따른다.
- 분리 확인: 이어서 시청 팝업 해제와 비활성 탭 광고 일시정지 자동 재개 로직은
  youtube-auto-resume.ps1로 빠졌고 youtube-ad-skip.ps1에는 남아 있지 않다.
- 정적 안전 검사: 포커스를 바꾸는 API·포커스 탈취 호출이 없고, 버튼 누름 실패를
  삼키지 않고 로그로 남기며, 창 판정 결과를 로그로 남긴다. -Diagnose는 읽기 전용이고
  싱글톤 잠금을 잡지 않는다. 트레이 설정·실행 인자 연결도 확인한다.
"""
import json
import re
import unittest
from pathlib import Path

HUB = Path(__file__).resolve().parents[1]
YOUTUBE = HUB / "youtube"
SCRIPT_PATH = YOUTUBE / "youtube-ad-skip.ps1"
COMMON_PATH = YOUTUBE / "youtube-common.ps1"
AUTO_RESUME_PATH = YOUTUBE / "youtube-auto-resume.ps1"
README = YOUTUBE / "README.md"
TRAY = HUB / "platform-windows" / "tray-status.ps1"
CONFIG = HUB / "tray-config.json"


def read_bytes(path):
    return Path(path).read_bytes()


def read(path):
    return read_bytes(path).decode("utf-8-sig").replace("\r\n", "\n")


def extract_pattern(script, variable):
    match = re.search(r"\$" + re.escape(variable) + r" = '([^']*)'", script)
    if match is None:
        raise AssertionError(f"${variable} pattern not found")
    return match.group(1)


def extract_skip_names(script):
    match = re.search(r"\$skipNames = @\((.*?)\)", script, re.S)
    if match is None:
        raise AssertionError("$skipNames list not found")
    return re.findall(r"'([^']*)'", match.group(1))


class YouTubeWindowTitleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = read(SCRIPT_PATH)
        cls.common = read(COMMON_PATH)
        cls.auto_resume = read(AUTO_RESUME_PATH)
        cls.pattern = extract_pattern(cls.common, "youTubeTitlePattern")
        cls.regex = re.compile(cls.pattern, re.IGNORECASE)

    def assertTitle(self, expected, title):
        self.assertEqual(bool(self.regex.search(title)), expected, title)

    def test_regular_chrome_tab_titles_match(self):
        for title in (
            "YouTube - Google Chrome",
            "YouTube - Chrome",
            "Some video title - YouTube - Google Chrome",
            "(3) Some video title - YouTube - Google Chrome",
            "Some video title - YouTube - Chromium",
            "Some video title - YouTube - Microsoft Edge",
        ):
            with self.subTest(title=title):
                self.assertTitle(True, title)

    def test_app_widget_window_titles_match(self):
        for title in (
            "YouTube",
            "Some video title - YouTube",
            "(3) Some video title - YouTube",
        ):
            with self.subTest(title=title):
                self.assertTitle(True, title)

    def test_non_youtube_titles_do_not_match(self):
        for title in (
            "YouTube Studio - Google Chrome",
            "YouTube Music - Google Chrome",
            "Video - YouTube Music",
            "YouTube - Google 검색 - Google Chrome",
            "Notes about YouTube - Visual Studio Code",
            "New Tab - Google Chrome",
            "YouTube Studio",
            "YouTube Music",
            "",
        ):
            with self.subTest(title=title):
                self.assertTitle(False, title)

    def test_old_hardcoded_title_check_is_gone(self):
        # 예전 버그: "YouTube - Chrome"으로 끝나는 제목만 찾았다.
        for script in (self.script, self.common, self.auto_resume):
            self.assertNotIn("YouTube - Chrome$", script)
            self.assertNotIn('EndsWith("YouTube - Chrome")', script)

    def test_window_title_predicate_is_shared(self):
        # 판정 규칙은 공용 youtube-common.ps1 한 곳에만 둔다.
        self.assertIn("function Test-YouTubeWindowTitle", self.common)
        self.assertIn("[ForegroundCheck]::FindYouTubeWindow($youTubeTitlePattern)", self.common)
        self.assertIn("IsYouTubeTitle(WindowTitle(hWnd), pattern)", self.common)
        self.assertIn("$fgIsYouTube = Test-YouTubeWindowTitle", self.common)
        self.assertIn("if (-not (Test-YouTubeWindowTitle $winTitle))", self.script)
        self.assertIn("if (Test-YouTubeWindowTitle ([string]$script:ytWindow.Current.Name))", self.common)
        for script in (self.script, self.auto_resume):
            with self.subTest(script=str(script)):
                self.assertIn(". (Join-Path $scriptDir 'youtube-common.ps1')", script)
                self.assertNotIn("$youTubeTitlePattern = '", script)
                self.assertNotIn("function Test-YouTubeWindowTitle", script)


class SkipButtonNameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = read(SCRIPT_PATH)
        cls.pattern = extract_pattern(cls.script, "skipNamePattern")
        cls.regex = re.compile(cls.pattern, re.IGNORECASE)
        cls.skip_names = extract_skip_names(cls.script)

    def assertSkipName(self, expected, name):
        self.assertEqual(bool(self.regex.match(name)), expected, name)

    def test_korean_button_names_match(self):
        for name in ("건너뛰기", "광고 건너뛰기", "동영상 건너뛰기", "광고 스킵", "스킵"):
            with self.subTest(name=name):
                self.assertSkipName(True, name)

    def test_english_button_names_match(self):
        for name in (
            "Skip",
            "Skip ad",
            "Skip Ad",
            "skip ad",
            "Skip ads",
            "Skip Ads",
            "Skip in 3",
            "Skip in 5 seconds",
            "Skip ad.",
            " Skip ",
        ):
            with self.subTest(name=name):
                self.assertSkipName(True, name)

    def test_unrelated_button_names_do_not_match(self):
        for name in (
            "Skip navigation",
            "skip ads now",
            "Pause (k)",
            "Settings",
            "Full screen (f)",
            "Next video",
            "광고",
            "건너뛰기 안내",
            "",
        ):
            with self.subTest(name=name):
                self.assertSkipName(False, name)

    def test_fast_path_names_follow_the_same_rule(self):
        self.assertGreater(len(self.skip_names), 0)
        for name in self.skip_names:
            with self.subTest(name=name):
                self.assertTrue(self.regex.match(name), name)
        core = {"Skip", "Skip ad", "Skip Ad", "Skip ads", "Skip Ads", "건너뛰기", "광고 건너뛰기"}
        self.assertTrue(core.issubset(set(self.skip_names)), sorted(core - set(self.skip_names)))

    def test_fast_path_and_regex_fallback_wiring(self):
        self.assertIn("function Test-SkipButtonName", self.script)
        self.assertIn("$skipNameConds = @($skipNames | ForEach-Object {", self.script)
        self.assertIn("$script:buttonCond = New-Object System.Windows.Automation.PropertyCondition(", self.script)
        self.assertIn("$script:skipCond = New-Object System.Windows.Automation.AndCondition(", self.script)
        self.assertIn("(New-Object System.Windows.Automation.OrCondition($skipNameConds)))", self.script)
        # 알려진 이름으로 못 찾을 때만 정해진 간격으로 버튼 전체를 정규식 재검사한다.
        self.assertIn("$script:lastDeepSkipScan", self.script)
        self.assertIn("Test-SkipButtonName $candName", self.script)
        self.assertIn(
            "foreach ($cand in $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $script:buttonCond)) {",
            self.script,
        )
        self.assertIn("youtube skip-like button names not matched", self.script)


class AdSkipSeparationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = read(SCRIPT_PATH)
        cls.common = read(COMMON_PATH)
        cls.auto_resume = read(AUTO_RESUME_PATH)

    def test_ad_skip_has_no_resume_prompt_or_ad_pause_logic(self):
        # 주석은 분리된 기능을 설명할 수 있으므로 코드 줄만 검사한다.
        code = "\n".join(
            line for line in self.script.splitlines() if not line.lstrip().startswith("#")
        )
        for needle in (
            "resumeTextPattern",
            "Invoke-ResumePlay",
            "TryPlayAsync",
            "Invoke-AdPausedResume",
            "Test-AdTitle",
            "resumePrompt",
            "resumeRetrySeconds",
            "adMaxDurationSeconds",
            "adTitlePatterns",
            "Continue watching",
            "이어서 시청",
            "동영상이 일시중지되었습니다",
        ):
            with self.subTest(needle=needle):
                self.assertNotIn(needle, code)

    def test_ad_skip_config_reads_only_ad_skip(self):
        code = "\n".join(
            line for line in self.script.splitlines() if not line.lstrip().startswith("#")
        )
        self.assertIn("$json.youtube.adSkip", code)
        self.assertNotIn("youtube.autoResume", code)
        self.assertNotIn("youtube.resumePrompt", code)
        # 폴링 중에는 미디어 세션을 조회하지 않는다(-Diagnose의 상태 출력만 예외).
        once = self.script.split("function Invoke-AdSkipOnce {", 1)[1].split("function Invoke-AdSkipDiagnose {", 1)[0]
        self.assertNotIn("Get-ChromeMediaSession", once)
        self.assertNotIn("Wait-WinRt", once)

    def test_shared_helpers_live_only_in_common(self):
        for needle in (
            "function Wait-WinRt",
            "function Get-ChromeMediaSession",
            "function Get-YouTubeWindow",
            "function Write-YouTubeWindowLog",
            "function Write-UnmatchedYouTubeWindowLog",
            "function Enter-YouTubeWatcherLock",
            "function Read-TrayConfigCached",
            "public static class ForegroundCheck",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.common)
                self.assertNotIn(needle, self.script)
                self.assertNotIn(needle, self.auto_resume)
        for script in (self.script, self.auto_resume):
            with self.subTest(script=str(script)):
                self.assertIn("$script:watcherLogPath = $logPath", script)

    def test_ad_skip_keeps_skip_behavior(self):
        for needle in ("$skipNamePattern", "function Test-SkipButtonName", "function Invoke-AdSkipOnce", "function Invoke-AdSkipDiagnose"):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.script)
        self.assertIn("$logDir = Join-Path $repoRoot 'tmp\\logs'", self.script)
        self.assertIn("$logPath = Join-Path $logDir 'youtube-ad-skip.log'", self.script)
        self.assertIn("New-Item -ItemType Directory -Path $logDir -Force", self.script)
        self.assertNotIn("$scriptDir 'youtube-ad-skip.log'", self.script)
        self.assertIn("youtube-ad-skip.lock", self.script)
        # 비슷한 버튼 이름 목록은 바뀔 때만 남긴다(재검사 간격마다 반복하지 않는다).
        self.assertIn("$script:lastSkipNearMissLog", self.script)
        self.assertIn("$script:lastSkipNearMissLog -ne $nearKey", self.script)


class WatcherSafetyStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = read_bytes(SCRIPT_PATH)
        cls.script = read(SCRIPT_PATH)
        cls.common_raw = read_bytes(COMMON_PATH)
        cls.common = read(COMMON_PATH)

    def test_script_has_utf8_bom_and_crlf(self):
        for raw in (self.raw, self.common_raw):
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))

    def test_does_not_steal_focus_or_send_input(self):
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

    def test_clicks_only_when_window_is_foreground(self):
        block = self.script.split("$btn = $null", 1)[1].split("if ($btn) {", 1)[0]
        self.assertIn("if ($isForeground) {", block)
        self.assertIn("$btn = $win.FindFirst(", block)
        # 예전에는 닿지 않는 배경 창 로그 분기가 있었다.
        self.assertNotIn("lastSkipBackgroundLog", self.script)
        self.assertNotIn("button present but window not foreground", self.script)

    def test_invoke_failure_is_logged_not_swallowed(self):
        self.assertRegex(
            self.script,
            r"\$invoke = \$btn\.GetCurrentPattern\(\[System\.Windows\.Automation\.InvokePattern\]::Pattern\)\s*\n"
            r"\s*\$invoke\.Invoke\(\)\s*\n"
            r"\s*\$actions\+\+\s*\n"
            r'\s*Write-YouTubeWatcherLog "youtube ad skipped button=[^\n]*\n'
            r'\s*\} catch \{\s*\n'
            r'\s*Write-YouTubeWatcherLog "youtube ad skip invoke failed button=',
        )

    def test_window_and_button_diagnostics_are_logged(self):
        # 창 판정 로그는 공용 모듈이, 건너뛰기 판정 로그는 이 스크립트가 남긴다.
        for needle in (
            "youtube window matched hwnd=",
            "youtube-like window title not matched",
            "youtube window not found",
            "youtube window open failed",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.common)
        for needle in (
            "youtube window title no longer matched",
            "youtube skip button not enabled yet button=",
            "youtube ad-skip watcher started pollSeconds=",
            "Write-YouTubeWindowLog -Handle",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.script)
        # 같은 창 판정을 폴링마다 반복 기록하지 않는다.
        self.assertIn("if ($script:lastWindowLog -eq $key) { return }", self.common)

    def test_diagnose_is_read_only_and_lock_free(self):
        self.assertIn("[switch]$Diagnose", self.script)
        self.assertIn("if (-not $Once -and -not $Diagnose) {", self.script)
        diagnose = self.script.split("function Invoke-AdSkipDiagnose {", 1)[1].split("\nif ($Diagnose) {", 1)[0]
        for forbidden in (".Invoke()", "Invoke-ResumePlay", "TryPlayAsync", "GetCurrentPattern", "Invoke-AdSkipOnce"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, diagnose)
        self.assertIn("ListVisibleTitles", diagnose)
        self.assertIn("Test-SkipButtonName", diagnose)
        self.assertIn("Test-YouTubeWindowTitle", diagnose)

    def test_chrome_window_class_keeps_single_source(self):
        # Chrome 창 클래스 이름은 platform-windows/web-widget.ps1 한 곳에만 둔다
        # (test_youtube_launcher_unify의 단일 출처 계약 유지).
        self.assertNotIn("Chrome_WidgetWin_1", self.script)
        self.assertNotIn("Chrome_WidgetWin_1", self.common)


class TrayWiringAndDocsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tray = read(TRAY)
        cls.config = json.loads(read(CONFIG))
        cls.readme = read(README)

    def test_tray_starts_watcher_with_config_path(self):
        self.assertIn("$adSkipScript = Join-Path $coreDir 'youtube\\youtube-ad-skip.ps1'", self.tray)
        self.assertIn("'-File', $adSkipScript, '-ConfigPath', $configPath", self.tray)
        self.assertIn("$bootCfg.youtube.adSkip.enabled", self.tray)

    def test_config_enables_ad_skip(self):
        ad_skip = self.config.get("youtube", {}).get("adSkip", {})
        self.assertIsInstance(ad_skip.get("enabled"), bool)
        self.assertGreaterEqual(int(ad_skip.get("pollSeconds", 0)), 1)

    def test_tray_menu_has_no_ad_skip_toggle(self):
        # 트레이 우클릭 메뉴의 YouTube 광고 스킵 토글은 제거되었다.
        self.assertNotIn("YouTube 광고 스킵", self.tray)
        self.assertNotIn("$adSkipItem", self.tray)
        self.assertNotIn("Start-AdSkipWatcher }", self.tray)

    def test_tray_autostarts_watcher_at_boot(self):
        self.assertIn(
            "if ($null -ne $bootCfg -and $null -ne $bootCfg.youtube -and $null -ne $bootCfg.youtube.adSkip -and $bootCfg.youtube.adSkip.enabled) {\n"
            "    Start-AdSkipWatcher\n"
            "}",
            self.tray,
        )
        self.assertIn("function Start-AdSkipWatcher {", self.tray)
        self.assertIn("function Stop-AdSkipWatcher {", self.tray)

    def test_readme_documents_matching_and_diagnostics(self):
        for needle in ("Google Chrome", "--app=", "-Diagnose", "youtube-like window title not matched", "건너뛰기"):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.readme)


if __name__ == "__main__":
    unittest.main()
