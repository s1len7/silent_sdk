"""Monitor 미니멀 개편·로딩 전용 SILENT 배너·4탭·Monitor 내 Storage 통합 회귀 테스트."""
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import tui  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

PAGE = tui_page.build_page_source()


def _tui_source(base):
    """tui.py 진입점과 화면 모듈(tui_*.py)의 소스를 합친다.

    화면 렌더링이 모듈로 나뉘어도 같은 회귀 검사를 유지하려고 계층 전체를 읽는다.
    """
    files = [base / "tui.py"] + sorted(base.glob("tui_*.py"))
    return "\n".join(path.read_text(encoding="utf-8") for path in files)


def _ss(html):
    idx = html.index("SS = ") + len("SS = ")
    ss, _ = json.JSONDecoder().raw_decode(html[idx:])
    return ss


class FourTabLayoutTest(unittest.TestCase):
    def test_web_tabs_are_four_without_storage(self):
        html = tui_page.page_html(8777)
        buttons = re.findall(r'<button[^>]*data-view="([^"]+)"[^>]*>([^<]+)</button>', html)
        # 웹 뷰 이름은 core.VIEW_ORDER의 monitor를 main으로 바꾼 것이다(Storage는 Monitor 하위)
        expected = ["main" if v == "monitor" else v for v in core.VIEW_ORDER]
        self.assertEqual([b[0] for b in buttons], expected)
        self.assertEqual([b[1] for b in buttons], [t["label"] for t in tui.APP_SHELL_TABS])
        ss = _ss(html)
        self.assertEqual(ss["views"], expected)
        self.assertNotIn("repo", ss["views"])
        # 숫자키는 VIEWS 길이(탭 수)까지만 동작한다
        self.assertIn("e.key <= String(VIEWS.length)", PAGE)
        self.assertIn('VIEW_ORDER = ("nexus", "monitor", "services", "ssh", "tasks", "agents", '
                      '"reason", "scrcpy", "m11", "macros", "settings")',
                      (HERE / "core.py").read_text(encoding="utf-8"))

    def test_tui_cycle_order_matches_four_tabs(self):
        order = ("nexus", "monitor", "services", "ssh", "tasks", "agents", "reason", "scrcpy", "m11", "macros", "settings")
        self.assertEqual(core.VIEW_ORDER, order)
        self.assertEqual([t["view"] for t in tui.APP_SHELL_TABS], list(order))
        for cur, nxt in zip(order, order[1:] + order[:1]):
            self.assertEqual(core.step_view(cur, 1), nxt)
        self.assertEqual(core.step_view("settings", 1), "nexus")
        src = _tui_source(HERE)
        for needle in ("def render_settings_frame(", "settings_view", "APP_SHELL_TABS",
                       'cur_view = (page_view or ("macros" if macros_view else "settings" if settings_view'):
            self.assertIn(needle, src, needle)

    def test_monitor_storage_summary_and_detail_toggle_are_inside_monitor(self):
        main_start = PAGE.index('<div id="main">')
        m11_start = PAGE.index('<div id="m11">')
        main_html = PAGE[main_start:m11_start]
        self.assertIn('id="storageSummary"', main_html)
        self.assertIn('id="repo"', main_html)
        self.assertIn('id="repoList"', main_html)
        self.assertLess(main_html.index('id="storageSummary"'),
                        main_html.index('id="repo"'))
        self.assertIn("toggleStorage", PAGE)
        self.assertIn("setRepoOpen", PAGE)
        self.assertIn("view === 'main') toggleStorage()", PAGE)
        self.assertIn("repoOpen = true; setView('main')", PAGE)
        self.assertIn("repoOpen = _pv === 'repo'", PAGE)
        # 내부 API 경로(`/api/repo-size`)·`core_repo_size.py` 호환 유지
        self.assertTrue((HERE / "core_repo_size.py").is_file())
        self.assertIn("/api/repo-size", (HERE / "monitor-server.py").read_text(encoding="utf-8"))
        self.assertIn("/api/repo-size", PAGE)


class LoadingBannerTest(unittest.TestCase):
    def test_web_loading_overlay_has_banner_spinner_and_heartbeat_css(self):
        self.assertIn('id="loading"', PAGE)
        self.assertIn('id="loadingBanner"', PAGE)
        self.assertIn('id="loadingSpin"', PAGE)
        self.assertIn('id="loadingWord"', PAGE)
        self.assertIn(">LOADING<", PAGE)
        self.assertIn("@keyframes loadingPulse", PAGE)
        self.assertIn("animation:loadingPulse", PAGE)
        self.assertIn("opacity:.35", PAGE)
        self.assertIn("filter:brightness", PAGE)
        # 배너는 서버가 tui.COMPACT_BANNER 단일 정본에서 주입한다
        ss = _ss(tui_page.page_html(8777))
        self.assertEqual(ss["banner"], list(tui.COMPACT_BANNER))
        self.assertEqual(ss["padH"], 0)

    def test_web_shows_loading_until_monitor_data_arrives_and_spinner_advances(self):
        for needle in ("function showLoading()", "function hideLoading()",
                       "buildLoadingBanner()", "if (!monLoaded) showLoading(); else hideLoading();",
                       "monLoaded = true;", "if (view !== 'main' || monLoaded) hideLoading();",
                       "loadingFrames", "loadingSpin", "classList.remove('hide')",
                       "classList.add('hide')"):
            self.assertIn(needle, PAGE, needle)
        # TUI 로딩 프레임과 웹은 같은 스피너 문자 집합을 쓴다
        self.assertIn("SPINNER_FRAMES", (HERE / "tui.py").read_text(encoding="utf-8"))

    def test_tui_normal_monitor_has_no_banner_loading_has_banner_and_loading(self):
        status = {"services": [], "ssh": {}, "version": {"label": "v1"}, "appName": "silent-hub"}
        normal = tui.render_frame(status, color=False, max_width=80, max_height=24)
        for banner_line in tui.COMPACT_BANNER:
            self.assertNotIn(banner_line.strip(), normal)
        loading = tui.render_frame(status, color=False, max_width=80, max_height=24,
                                   loading=True, loading_frame=4)
        plain = tui.ANSI_RE.sub("", loading)
        for banner_line in tui.COMPACT_BANNER:
            self.assertIn(banner_line.strip(), plain)
        self.assertIn("LOADING", plain)
        self.assertTrue(any(ch in plain for ch in tui.SPINNER_FRAMES))

    def test_loading_pulse_is_smooth_and_restricted_palette_stays_in_EGA(self):
        pal = core.THEMES["crt-green"]
        lum = [sum(tui._loading_word_rgb(pal, i)) for i in range(tui.LOADING_PULSE_FRAMES)]
        self.assertGreater(max(lum), min(lum))
        self.assertEqual(tui._loading_word_rgb(pal, 4), tui._scale_rgb(pal["banner"][2], 1.0))
        # 사인파라 이웃 프레임 간 변화가 완만하다
        diffs = [abs(lum[i] - lum[(i + 1) % len(lum)]) for i in range(len(lum))]
        self.assertLess(max(diffs), (max(lum) - min(lum)) * 0.5)
        ega = tui._theme_palette("ega")
        allowed = set(core.EGA_16)
        for i in range(tui.LOADING_PULSE_FRAMES):
            self.assertIn(tui._loading_word_rgb(ega, i), allowed)


class NexusFocusCollapseWiringTest(unittest.TestCase):
    def test_web_focus_and_collapse_are_linked(self):
        for needle in ("function effNexusMin()", "return nexusMin || !nexusFocus;",
                       "nexusFocus = !!on;", "nexusMin = !on;",
                       "nexusMin = !effNexusMin();",
                       "if (view === 'nexus') { nexusMin = true; nexusFocus = false; }",
                       "setNexusFocus(false);   // 바깥 클릭", "e.key === 'Enter' || e.key === '/'",
                       "if (effNexusMin()) q.set('min', '1')"):
            self.assertIn(needle, PAGE, needle)

    def test_tui_focus_and_collapse_are_linked(self):
        src = _tui_source(HERE)
        for needle in ("minimized = bool(minimized) or not focused",
                       "elif key in (\"enter\", \"/\"):",
                       "nexus_minimized = True",
                       "def render_settings_frame("):
            self.assertIn(needle, src, needle)


class MonitorMinimalWebToneTest(unittest.TestCase):
    def test_web_monitor_is_minimal_and_selected_row_only_detail(self):
        main = PAGE[PAGE.index('<div id="main">'):PAGE.index('<div id="m11">')]
        # 큰 카드 장식(둥근 모서리·큰 패딩) 없이 얇은 행
        self.assertNotIn("border-radius:10px", main)
        page_css = PAGE[PAGE.index("<style>"):PAGE.index("</style>")]
        self.assertIn(".mrow { display:flex;", page_css)
        self.assertIn("background:transparent", page_css)
        # 웹 Monitor의 선택 행 상세 DOM은 없어지고 TUI 모니터(tui_monitor.py)가 맡는다
        monitor_py = (HERE / "tui_monitor.py").read_text(encoding="utf-8")
        self.assertIn("# 선택된 항목만 상세/제어 안내를 한 줄로 보여 준다", monitor_py)
        self.assertIn('sel_svc = shown[selected] if shown and 0 <= selected < len(shown) else None',
                      monitor_py)
        self.assertIn("detail_line = _c(_clip(\" \" + detail_plain, inner_w), "
                      "_fg_code(pal[\"text_dim\"]), color_on)", monitor_py)
        self.assertIn("if detail_line:", monitor_py)
        self.assertIn("lines.append(_box_line(detail_line, inner_w, color_on, border_code))",
                      monitor_py)
        self.assertIn("classList.toggle('on'", PAGE)

    def test_spectrum_default_follows_theme_palette(self):
        for name in core.THEME_NAMES:
            self.assertIs(core.THEMES[name].get("spectrumRainbow"), False, name)
        src = _tui_source(HERE)
        self.assertIn("def render_spectrum_bars(bands, width, height=2, palette=None, rainbow=False):", src)
        self.assertIn("use_rainbow = bool(rainbow)", src)


if __name__ == "__main__":
    unittest.main()
