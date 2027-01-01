"""YouTube 위젯 창 실행 경로 공통화 회귀 테스트.

- 트레이 메뉴(`▶ YouTube 재생`·`🪟 YouTube 위젯 창`)와 PhoneBox·monitor·remote-mcp
  진입점이 모두 youtube/youtube-singleton.ps1을 거치는지
- youtube-singleton.ps1의 play/widget 경로가 같은 공용 실행기(open-web-widget.ps1)를
  같은 인자로 호출하고 일반 Chrome 창(`Start-Process $Url`)을 열지 않는지
- Chrome 창·탭 탐색(`Chrome_WidgetWin_1`)이 platform-windows/web-widget.ps1 한 곳에만
  있고 youtube-singleton.ps1·open-web-widget.ps1이 그것을 dot-source하는지
"""
import json
import re
import unittest
from pathlib import Path

HUB = Path(__file__).resolve().parents[1]
YOUTUBE = HUB / "youtube"
PLATFORM = HUB / "platform-windows"
SINGLETON = YOUTUBE / "youtube-singleton.ps1"
OPENER = PLATFORM / "open-web-widget.ps1"
HELPER = PLATFORM / "web-widget.ps1"
TRAY = PLATFORM / "tray-status.ps1"
REPO_ROOT = HUB.parents[1]

LAUNCHER_CALL = "& $widgetLauncher -Url $Url -TitlePattern 'YouTube' -MatchTab"


def read(path):
    return parse(path).replace("\r\n", "\n")


def parse(path):
    return Path(path).read_text(encoding="utf-8-sig")


class YouTubeLauncherUnificationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.singleton = read(SINGLETON)
        cls.opener = read(OPENER)
        cls.helper = read(HELPER)
        cls.tray = read(TRAY)

    def test_shared_files_exist(self):
        self.assertTrue(SINGLETON.is_file())
        self.assertTrue(OPENER.is_file())
        self.assertTrue(HELPER.is_file())

    def test_tray_menu_routes_play_and_widget_to_singleton(self):
        self.assertIn(
            "foreach ($ytMode in @('play', 'pause', 'find', 'widget'))",
            self.tray,
        )
        self.assertIn("'play' { '▶ YouTube 재생' }", self.tray)
        self.assertIn("'widget' { '🪟 YouTube 위젯 창' }", self.tray)
        self.assertIn("Join-Path $coreDir 'youtube\\youtube-singleton.ps1'", self.tray)
        self.assertIn("'-Mode', $ytMode", self.tray)
        self.assertIn("'-ConfigPath', $ytConfig", self.tray)

    def test_play_and_widget_share_one_launcher_call(self):
        self.assertNotIn("Start-Process", self.singleton)
        self.assertNotIn("chrome.exe", self.singleton.lower())
        self.assertIn(
            "$widgetLauncher = Join-Path $PSScriptRoot '..\\platform-windows\\open-web-widget.ps1'",
            self.singleton,
        )
        calls = [m.strip() for m in re.findall(r"&\s+\$widgetLauncher[^\n]*", self.singleton)]
        self.assertEqual(calls, [LAUNCHER_CALL, LAUNCHER_CALL])

        widget_block = self.singleton.split("if ($Mode -eq 'widget') {", 1)[1].split("}", 1)[0]
        self.assertIn(LAUNCHER_CALL, widget_block)

        play_block = self.singleton.split("if ($Mode -eq 'play' -or $Mode -eq 'on') {", 1)[1]
        launch_tail = play_block.split("} else {", 1)[1]
        self.assertIn(LAUNCHER_CALL, launch_tail)

    def test_singleton_reuses_shared_window_lookup(self):
        self.assertIn(
            ". (Join-Path $PSScriptRoot '..\\platform-windows\\web-widget.ps1')",
            self.singleton,
        )
        self.assertNotIn("function Find-YouTubeTab", self.singleton)
        self.assertNotIn("function Select-YouTubeTab", self.singleton)
        self.assertNotIn("Chrome_WidgetWin_1", self.singleton)
        self.assertGreaterEqual(
            self.singleton.count(
                "Find-WebWidgetWindow -TitlePattern 'YouTube' -IncludeTab"
            ),
            4,
        )
        self.assertIn("Select-WebWidgetWindow -Found $found", self.singleton)

    def test_open_web_widget_launches_app_mode_via_shared_helper(self):
        self.assertIn(". (Join-Path $PSScriptRoot 'web-widget.ps1')", self.opener)
        self.assertIn('"--app=$Url"', self.opener)
        self.assertIn('"--window-size=$Width,$Height"', self.opener)
        self.assertIn(
            "Find-WebWidgetWindow -TitlePattern $TitlePattern -IncludeTab:$MatchTab",
            self.opener,
        )
        self.assertIn("Select-WebWidgetWindow -Found $existing", self.opener)
        self.assertNotIn("Chrome_WidgetWin_1", self.opener)
        self.assertNotIn("function Find-WidgetWindow", self.opener)

    def test_chrome_window_enumeration_has_single_source(self):
        owners = set()
        for path in HUB.rglob("*.ps1"):
            if "Chrome_WidgetWin_1" in parse(path):
                owners.add(path.resolve())
        self.assertEqual(owners, {HELPER.resolve()})
        self.assertEqual(
            self.helper.count("'Chrome_WidgetWin_1'"),
            1,
        )
        self.assertIn("function Find-WebWidgetWindow", self.helper)
        self.assertIn("function Select-WebWidgetWindow", self.helper)

    def test_home_assistant_uses_same_widget_opener(self):
        ha = read(HUB / "home-assistant" / "open-ha-widget.ps1")
        self.assertIn(
            "Join-Path $PSScriptRoot '..\\platform-windows\\open-web-widget.ps1'", ha
        )
        self.assertNotIn("Start-Process", ha)

    def test_other_youtube_entry_points_route_through_singleton(self):
        monitor = read(HUB / "monitor-server.py")
        self.assertIn('os.path.join(HERE, "youtube", "youtube-singleton.ps1")', monitor)
        self.assertIn('mode = "toggle" if action == "play-pause" else action', monitor)
        self.assertNotIn("chrome.exe", monitor.lower())

        launcher = read(PLATFORM / "launch-widget.ps1")
        self.assertIn("'..\\youtube\\youtube-singleton.ps1'", launcher)
        self.assertIn("$params = @{ Mode = 'widget'; ConfigPath = $trayConfig }", launcher)
        self.assertNotIn("chrome.exe", launcher.lower())

        phonebox = json.loads(parse(REPO_ROOT / "devices" / "desktop" / "phonebox" / "config.json"))
        args = []
        def collect(node):
            if isinstance(node, dict):
                if "args" in node and isinstance(node["args"], str):
                    args.append(node["args"])
                for value in node.values():
                    collect(value)
            elif isinstance(node, list):
                for value in node:
                    collect(value)
        collect(phonebox)
        yt_args = [a for a in args if "youtube-singleton.ps1" in a]
        self.assertTrue(any("-Mode on" in a for a in yt_args))
        self.assertTrue(any("-Mode off" in a for a in yt_args))
        for a in yt_args:
            self.assertNotIn("chrome", a.lower())

    def test_docs_describe_shared_launcher(self):
        yt_readme = read(YOUTUBE / "README.md")
        self.assertIn("open-web-widget.ps1", yt_readme)
        self.assertIn("web-widget.ps1", yt_readme)
        hub_readme = read(HUB / "README.md")
        self.assertIn("같은 공용 위젯 실행기", hub_readme)
        platform_readme = read(PLATFORM / "README.md")
        self.assertIn("open-web-widget.ps1", platform_readme)
        self.assertIn("web-widget.ps1", platform_readme)


if __name__ == "__main__":
    unittest.main()
