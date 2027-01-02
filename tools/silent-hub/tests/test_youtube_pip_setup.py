"""유튜브 위젯 Chrome 내장 자동 PiP 설정 도우미·문서 회귀 테스트.

- `youtube/setup-youtube-pip.ps1`: UTF-8 BOM+CRLF, Chrome 경로·버전(내장 자동 PiP는
  Chrome 134+) 확인, 공식 설정/플래그 주소 안내, `-OpenSettings`/`-OpenFlags`일 때만
  Chrome 실행(프로필·확장·디버거 조작 없음), 최소화(hidden)에는 내장 자동 PiP가
  뜨지 않는다는 안내.
- `platform-windows/open-web-widget.ps1`: 390×844·WorkingArea 정중앙·`--window-position`
  계약과 단일 Start-Process 유지, 확장 자동 로드·프로필 분리 없음.
- `youtube/README.md`: Chrome 공식 문서·Chromium 저장소(BSD-3-Clause)·최소화 한계
  (`kHidden`)와 검토한 오픈소스 확장의 공식 사이트·GitHub·라이선스·최근 푸시 기록.
"""
import unittest
from pathlib import Path

HUB = Path(__file__).resolve().parents[1]
YOUTUBE = HUB / "youtube"
PLATFORM = HUB / "platform-windows"
SETUP = YOUTUBE / "setup-youtube-pip.ps1"
OPENER = PLATFORM / "open-web-widget.ps1"
YT_README = YOUTUBE / "README.md"
PLATFORM_README = PLATFORM / "README.md"

CHROME_PATHS = [
    r'"$env:ProgramFiles\Google\Chrome\Application\chrome.exe"',
    r'"${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe"',
    r'"$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"',
]

OSS_CANDIDATES = [
    ("https://github.com/apotenza92/chrome-auto-pip", "2027-01-01"),
    ("https://github.com/seanharsh/better-auto-pip", "2026-12-16"),
    ("https://github.com/irumvag/auto-video-pip", "2026-12-14"),
    ("https://github.com/hong-tm/Auto-Picture-in-Picture", "2026-12-08"),
    ("https://github.com/FahadBinHussain/picture-in-picture-chrome-extension", "2026-11-11"),
    ("https://github.com/Ryan-the-hito/Dandelion", "2026-03-21"),
    ("https://github.com/4uthen7/Auto-PiP", "2026-02-12"),
    ("https://github.com/CinloDev/pi-youtube-player", "2026-12-23"),
    ("https://github.com/rokyh459/YT-Tracker-Ads-Blocker-Extenction", "2026-12-23"),
]


def read_bytes(path):
    return Path(path).read_bytes()


def read(path):
    return read_bytes(path).decode("utf-8-sig").replace("\r\n", "\n")


class YouTubePipSetupScriptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.setup = read(SETUP)
        cls.opener = read(OPENER)

    def test_setup_script_is_utf8_bom_crlf(self):
        self.assertTrue(SETUP.is_file())
        raw = read_bytes(SETUP)
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))

    def test_parameters_and_chrome_lookup_match_widget_launcher(self):
        self.assertIn("[switch]$OpenSettings", self.setup)
        self.assertIn("[switch]$OpenFlags", self.setup)
        for path in CHROME_PATHS:
            self.assertIn(path, self.setup)
            self.assertIn(path, self.opener)

    def test_reports_chrome_version_and_official_urls(self):
        self.assertIn("VersionInfo.ProductVersion", self.setup)
        self.assertIn("$major -ge 134", self.setup)
        self.assertIn(
            "chrome://settings/content/autoPictureInPicture", self.setup
        )
        self.assertIn(
            "chrome://flags/#auto-picture-in-picture-on-window-occluded",
            self.setup,
        )
        self.assertIn("youtube.com", self.setup)
        self.assertIn("minimize", self.setup)
        self.assertIn("hidden", self.setup)

    def test_opens_chrome_only_on_request_without_profile_or_debugger_changes(self):
        start_lines = [line for line in self.setup.splitlines() if "Start-Process" in line]
        self.assertEqual(len(start_lines), 1)
        self.assertIn("Start-Process -FilePath $chrome -ArgumentList $chromeArgs", start_lines[0])
        self.assertIn("if ($chromeArgs.Count -gt 0) {", self.setup)
        self.assertLess(
            self.setup.index("if ($OpenSettings) { $chromeArgs +="),
            self.setup.index("Start-Process -FilePath $chrome"),
        )
        self.assertLess(
            self.setup.index("if ($OpenFlags) { $chromeArgs +="),
            self.setup.index("Start-Process -FilePath $chrome"),
        )
        self.assertNotIn("chrome.debugger", self.setup)
        self.assertNotIn("Preferences", self.setup)
        self.assertNotIn("--load-extension", self.setup)
        self.assertNotIn("user-data-dir", self.setup)

    def test_no_extension_files_are_vendored(self):
        self.assertEqual(list(YOUTUBE.glob("*.js")), [])
        self.assertEqual(list(YOUTUBE.glob("*.json")), [])

    def test_widget_launcher_contract_stays_intact(self):
        self.assertIn("[int]$Width = 390,", self.opener)
        self.assertIn("[int]$Height = 844,", self.opener)
        self.assertIn(
            "$area = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea",
            self.opener,
        )
        self.assertIn(
            "$x = $area.X + [Math]::Max(0, [int](($area.Width - $Width) / 2))",
            self.opener,
        )
        self.assertIn(
            "$y = $area.Y + [Math]::Max(0, [int](($area.Height - $Height) / 2))",
            self.opener,
        )
        self.assertIn('"--app=$Url"', self.opener)
        self.assertIn('"--window-size=$Width,$Height"', self.opener)
        start_lines = [line for line in self.opener.splitlines() if "Start-Process" in line]
        self.assertEqual(len(start_lines), 1)
        self.assertIn('"--window-position=$x,$y"', start_lines[0])
        self.assertNotIn("--load-extension", self.opener)
        self.assertNotIn("user-data-dir", self.opener)
        self.assertNotIn("chrome.debugger", self.opener)


class YouTubePipDocumentationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readme = read(YT_README)
        cls.platform_readme = read(PLATFORM_README)

    def test_readme_documents_setup_helper_and_official_sources(self):
        self.assertIn("setup-youtube-pip.ps1", self.readme)
        self.assertIn("chrome://settings/content/autoPictureInPicture", self.readme)
        self.assertIn(
            "chrome://flags/#auto-picture-in-picture-on-window-occluded",
            self.readme,
        )
        self.assertIn(
            "https://developer.chrome.com/blog/automatic-picture-in-picture-media-playback",
            self.readme,
        )
        self.assertIn("https://support.google.com/chrome/answer/9692215", self.readme)
        self.assertIn("https://github.com/chromium/chromium", self.readme)
        self.assertIn("BSD-3-Clause", self.readme)
        self.assertIn("auto_picture_in_picture_tab_helper.cc", self.readme)
        self.assertIn("html_video_element_picture_in_picture.cc", self.readme)

    def test_readme_records_minimize_limitation_honestly(self):
        self.assertIn("최소화할 때는 Chrome 내장 자동 PiP가 뜨지 않습니다", self.readme)
        self.assertIn("kHidden", self.readme)
        self.assertIn("HIDDEN", self.readme)
        self.assertIn("chrome.debugger", self.readme)
        self.assertIn("userGesture: true", self.readme)
        self.assertIn("NotAllowedError", self.readme)

    def test_readme_records_oss_review_fields(self):
        self.assertIn("| 후보 | 공식 사이트·설치 | GitHub 저장소 | 라이선스 | 최근 푸시 |", self.readme)
        self.assertIn(
            "https://chromewebstore.google.com/detail/automatic-picture-in-pict/dmjccoaplbldlhhljlcldhaciadfhkcj",
            self.readme,
        )
        self.assertIn(
            "https://chromewebstore.google.com/detail/better-auto-pip/fhlnhgbimopgpeemkifjgeepoinamikl",
            self.readme,
        )
        self.assertIn("https://greasyfork.org/zh-CN/scripts/516762-auto-picture-in-picture", self.readme)
        self.assertIn("Apache-2.0", self.readme)
        self.assertIn("GPL-3.0", self.readme)
        self.assertIn("미선언(LICENSE 없음)", self.readme)
        self.assertIn("MIT", self.readme)
        for url, pushed in OSS_CANDIDATES:
            self.assertIn(url, self.readme)
            self.assertIn(pushed, self.readme)

    def test_platform_readme_links_setup_helper(self):
        self.assertIn("../youtube/setup-youtube-pip.ps1", self.platform_readme)
        self.assertIn("자동 PiP (Chrome 내장)", self.platform_readme)


if __name__ == "__main__":
    unittest.main()
