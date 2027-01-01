"""유튜브 광고 스킵 감시(youtube/youtube-ad-skip.ps1) 회귀 테스트.

- 창 제목 판정: 일반 Chrome 탭 창("... - Google Chrome", "... - Chrome")과
  Chrome --app= 위젯 창("YouTube", "<영상 제목> - YouTube")을 모두 유튜브 창으로
  인정하고, YouTube Studio·YouTube Music·검색 결과 같은 다른 제목은 제외한다.
  (예전에는 제목이 "YouTube - Chrome"으로 끝나는 창만 찾아 두 창 모두를 놓쳤다.)
- 건너뛰기 버튼 이름 판정: 한국어·영어 이름과 "Skip in 3" 카운트다운을 받아들이고
  "Skip navigation" 같은 다른 버튼은 제외한다. 빠른 UIA 조건에 쓰는 이름 목록도
  같은 규칙을 따른다.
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
        cls.pattern = extract_pattern(cls.script, "youTubeTitlePattern")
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
        self.assertNotIn("YouTube - Chrome$", self.script)
        self.assertNotIn('EndsWith("YouTube - Chrome")', self.script)

    def test_window_title_predicate_is_shared(self):
        self.assertIn("function Test-YouTubeWindowTitle", self.script)
        self.assertIn("[ForegroundCheck]::FindYouTubeWindow($youTubeTitlePattern)", self.script)
        self.assertIn("IsYouTubeTitle(WindowTitle(hWnd), pattern)", self.script)
        self.assertIn("$fgIsYouTube = Test-YouTubeWindowTitle", self.script)
        self.assertIn("if (-not (Test-YouTubeWindowTitle $winTitle))", self.script)
        self.assertIn("if (Test-YouTubeWindowTitle ([string]$script:ytWindow.Current.Name))", self.script)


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
        # 알려진 이름으로 못 찾을 때만 retrySeconds 간격으로 버튼 전체를 정규식 재검사한다.
        self.assertIn("$script:lastDeepSkipScan", self.script)
        self.assertIn("Test-SkipButtonName $candName", self.script)
        self.assertIn(
            "foreach ($cand in $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $script:buttonCond)) {",
            self.script,
        )
        self.assertIn("youtube skip-like button names not matched", self.script)


class WatcherSafetyStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = read_bytes(SCRIPT_PATH)
        cls.script = read(SCRIPT_PATH)

    def test_script_has_utf8_bom_and_crlf(self):
        self.assertTrue(self.raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", self.raw.replace(b"\r\n", b""))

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
            r'\s*Write-WatcherLog "youtube ad skipped button=[^\n]*\n'
            r'\s*\} catch \{\s*\n'
            r'\s*Write-WatcherLog "youtube ad skip invoke failed button=',
        )

    def test_window_and_button_diagnostics_are_logged(self):
        for needle in (
            "youtube window matched hwnd=",
            "youtube-like window title not matched",
            "youtube window not found",
            "youtube window open failed",
            "youtube window title no longer matched",
            "youtube skip button not enabled yet button=",
            "youtube ad-skip watcher started pollSeconds=",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.script)
        # 같은 창 판정을 폴링마다 반복 기록하지 않는다.
        self.assertIn("if ($script:lastWindowLog -eq $key) { return }", self.script)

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
