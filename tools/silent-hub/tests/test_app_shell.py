"""공통 앱 쉘(3단 / 확장형 4단) 단위 테스트.

- app_shell_layout: 기본 3단·확장 4단 좌표(menu_row·tab_row·content_top·content_height·status_row)
- app_shell_click_tab: 5개 탭 히트박스 정확 매핑, 탭 바 밖/다른 행은 None
- render_app_shell: 40~200 x 10~50 폭·높이 오버플로 0건, 메뉴바·탭 축약·버전·상태표시줄
- core.get_tui_shell_config: 기본값(menuBar=True)·부분 설정 병합·잘못된 값 폴백·tray-config.json 정합성
- README·tui.py 반영 확인
"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import tui  # noqa: E402

TABS = [t["view"] for t in tui.APP_SHELL_TABS]
VERSION = "v2026.12.31.0339"
WIDTHS = (40, 50, 60, 78, 80, 100, 132, 200)
HEIGHTS = (10, 12, 24, 30, 50)


def _plain(frame):
    return [tui.ANSI_RE.sub("", line) for line in frame.split("\n")]


class AppShellLayoutTest(unittest.TestCase):
    def test_default_three_row_layout(self):
        w, h = 80, 24
        lay = tui.app_shell_layout(w, h)
        self.assertIsNone(lay["menu_row"])
        self.assertEqual(lay["tab_row"], 0)
        self.assertEqual(lay["status_row"], h - 1)
        self.assertEqual(lay["content_top"], 1)
        self.assertEqual(lay["content_height"], h - 2)

    def test_extended_four_row_layout(self):
        w, h = 80, 24
        lay = tui.app_shell_layout(w, h, show_menu_bar=True)
        self.assertEqual(lay["menu_row"], 0)
        self.assertEqual(lay["tab_row"], 1)
        self.assertEqual(lay["status_row"], h - 1)
        self.assertEqual(lay["content_top"], 2)
        self.assertEqual(lay["content_height"], h - 3)

    def test_optional_rows_can_be_disabled(self):
        lay = tui.app_shell_layout(80, 24, show_menu_bar=False, show_tab_bar=False,
                                   show_status_bar=False)
        self.assertIsNone(lay["menu_row"])
        self.assertIsNone(lay["tab_row"])
        self.assertIsNone(lay["status_row"])
        self.assertEqual(lay["content_top"], 0)
        self.assertEqual(lay["content_height"], 24)
        self.assertEqual(lay["tabs"], [])

    def test_tabs_cover_all_four_views_without_overlap(self):
        # 탭 순서·구성은 core.VIEW_ORDER에서 파생한 APP_SHELL_TABS가 정본이다
        self.assertEqual(TABS, list(core.VIEW_ORDER))
        for width in (64, 80, 132):
            for show_menu in (False, True):
                lay = tui.app_shell_layout(width, 24, show_menu_bar=show_menu)
                tabs = lay["tabs"]
                self.assertEqual([t["view"] for t in tabs], TABS, f"width={width}")
                prev_x1 = None
                for tab in tabs:
                    self.assertTrue(set(tab) >= {"view", "label", "x0", "x1"})
                    if prev_x1 is None:
                        self.assertEqual(tab["x0"], 0)
                    else:
                        self.assertEqual(tab["x0"], prev_x1 + 2)  # 사이에 │ 한 칸
                    self.assertGreaterEqual(tab["x1"], tab["x0"])
                    self.assertLess(tab["x1"], width)
                    prev_x1 = tab["x1"]
        # 좁은 폭에서는 왼쪽부터 들어가는 탭만 남는다(VIEW_ORDER의 prefix, 넘침 0)
        for width in (40, 50):
            for show_menu in (False, True):
                lay = tui.app_shell_layout(width, 24, show_menu_bar=show_menu)
                views = [t["view"] for t in lay["tabs"]]
                self.assertTrue(views, f"width={width}")
                self.assertEqual(views, TABS[:len(views)], f"width={width}")
                for tab in lay["tabs"]:
                    self.assertLess(tab["x1"], width, f"width={width}")
                for a, b in zip(lay["tabs"], lay["tabs"][1:]):
                    self.assertEqual(b["x0"], a["x1"] + 2)

    def test_layout_has_no_overflow_at_any_size(self):
        for width in WIDTHS:
            for height in HEIGHTS:
                for show_menu in (False, True):
                    lay = tui.app_shell_layout(width, height, show_menu_bar=show_menu)
                    self.assertGreaterEqual(lay["content_height"], 0)
                    for tab in lay["tabs"]:
                        self.assertLess(tab["x1"], width)


class AppShellClickTabTest(unittest.TestCase):
    def test_every_tab_hitbox_maps_to_view(self):
        for width in (40, 60, 80, 132):
            for show_menu in (False, True):
                lay = tui.app_shell_layout(width, 24, show_menu_bar=show_menu)
                for tab in lay["tabs"]:
                    mid = (tab["x0"] + tab["x1"]) // 2
                    for col in (tab["x0"], mid, tab["x1"]):
                        self.assertEqual(
                            tui.app_shell_click_tab(col, lay["tab_row"], lay),
                            tab["view"],
                            f"width={width} col={col} tab={tab}",
                        )

    def test_click_outside_hitboxes_returns_none(self):
        lay = tui.app_shell_layout(80, 24, show_menu_bar=True)
        self.assertIsNone(tui.app_shell_click_tab(-1, lay["tab_row"], lay))
        self.assertIsNone(tui.app_shell_click_tab(79, lay["tab_row"], lay))
        self.assertIsNone(tui.app_shell_click_tab(0, lay["content_top"], lay))
        self.assertIsNone(tui.app_shell_click_tab(0, lay["status_row"], lay))
        tabs = lay["tabs"]
        for a, b in zip(tabs, tabs[1:]):
            sep_col = a["x1"] + 1
            self.assertIsNone(tui.app_shell_click_tab(sep_col, lay["tab_row"], lay))

    def test_no_tab_bar_layout_returns_none(self):
        lay = tui.app_shell_layout(80, 24, show_tab_bar=False)
        self.assertIsNone(tui.app_shell_click_tab(0, 0, lay))
        self.assertIsNone(tui.app_shell_click_tab(0, 0, None))


class RenderAppShellTest(unittest.TestCase):
    BODY = [f"body line {i}" for i in range(80)]

    def _render(self, width, height, show_menu, color=False, **kw):
        opts = dict(active_view="nexus", body_lines=self.BODY, version=VERSION,
                    state="LISTENING", theme="ega", voice_backend="builtin", color=color,
                    show_menu_bar=show_menu)
        opts.update(kw)
        return tui.render_app_shell(width, height, **opts)

    def test_dimensions_never_overflow(self):
        for width in WIDTHS:
            for height in HEIGHTS:
                for show_menu in (False, True):
                    for color in (False, True):
                        frame = self._render(width, height, show_menu, color=color)
                        lines = frame.split("\n")
                        self.assertEqual(len(lines), height, f"{width}x{height}")
                        for ln in lines:
                            self.assertLessEqual(tui._disp_width(ln), width,
                                                 f"{width}x{height} menu={show_menu} color={color}")

    def test_menu_bar_only_when_enabled(self):
        four = _plain(self._render(80, 24, True))
        three = _plain(self._render(80, 24, False))
        self.assertIn("File  View  Theme  Voice  Help", four[0])
        self.assertNotIn("File  View", three[0])
        self.assertIn("Nx", three[0])

    def test_tab_bar_active_highlight_and_labels(self):
        for active, label in (("nexus", "Nexus"), ("services", "Services"),
                              ("storage", "Storage"), ("m11", "M11"),
                              ("settings", "Settings")):
            lines = _plain(self._render(100, 24, True, active_view=active))
            tab_line = lines[1]
            self.assertIn(f"[{label}]", tab_line)
            for tab in TABS:
                if tab != active:
                    other = next(t["label"] for t in tui.APP_SHELL_TABS if t["view"] == tab)
                    self.assertNotIn(f"[{other}]", tab_line)
        # 전환 호환 별칭: 구 Monitor(main·monitor)는 Services를, 구 Storage(repo·repo_size)는 Storage를 강조한다
        self.assertIn("[Services]", _plain(self._render(100, 24, True, active_view="main"))[1])
        self.assertIn("[Services]", _plain(self._render(100, 24, True, active_view="monitor"))[1])
        self.assertIn("[Storage]", _plain(self._render(100, 24, True, active_view="repo"))[1])
        self.assertIn("[Storage]", _plain(self._render(100, 24, True, active_view="repo_size"))[1])

    def test_tab_bar_uses_exact_spec_order_wide(self):
        lines = _plain(self._render(100, 24, True))
        tab_line = lines[1]
        self.assertIn("[Nexus]│ Services │ Storage │ SSH │ Tasks │ Agents │ Reason │ Phones │ M11 │ Macros │ Settings",
                      tab_line)
        self.assertNotIn("Monitor", tab_line)
        self.assertNotIn("Chat", tab_line)

    def test_narrow_width_abbreviates_tabs_and_drops_version(self):
        lines = _plain(self._render(30, 24, True))
        tab_line = lines[1]
        self.assertNotIn("Nexus", tab_line)      # 짧은 라벨(Nx)
        self.assertIn("Nx", tab_line)
        self.assertIn("Svc", tab_line)
        # 폭 30에는 앞쪽 5탭(Nx/Svc/Stg/SSH/Tsk)까지만 들어가고 Set은 잘린다
        self.assertNotIn("Set", tab_line)
        self.assertIn("Stg", tab_line)
        self.assertNotIn(VERSION, tab_line)
        self.assertLessEqual(tui._disp_width(tab_line), 30)
        # 폭 64에서는 11탭 짧은 라벨이 모두 들어간다
        wide_enough = _plain(self._render(64, 24, True))[1]
        self.assertIn("Stg", wide_enough)
        self.assertIn("Rsn", wide_enough)
        self.assertIn("Phn", wide_enough)
        self.assertIn("Set", wide_enough)
        self.assertLessEqual(tui._disp_width(wide_enough), 64)

    def test_version_and_datetime_are_in_header_only(self):
        for show_menu in (False, True):
            lines = _plain(self._render(120, 24, show_menu))
            tab_line = next(l for l in lines if "Nexus" in l)
            # 개별 탭(탭 바 포함) 안에는 버전을 더 이상 표시하지 않는다
            self.assertNotIn(VERSION, tab_line)
            self.assertEqual(tui._disp_width(tab_line), 120)
        for show_menu in (False, True):
            lines = _plain(self._render(120, 24, show_menu))
            header = lines[0]
            if show_menu:
                self.assertIn("File  View  Theme  Voice  Help", header)
                # 헤더 오른쪽에 버전과 현재 일시(YYYY-MM-DD HH:MM)가 함께 있다
                self.assertRegex(header,
                                 re.escape(VERSION) + r"  \d{4}-\d{2}-\d{2} \d{2}:\d{2}\s*$")
                self.assertEqual(tui._disp_width(header), 120)
            else:
                # 3단(메뉴바 없음)에는 헤더가 없어 버전·일시를 표시할 자리가 없다
                self.assertNotIn(VERSION, header)
                self.assertIn("[Nexus]", header)

    def test_narrow_header_keeps_datetime_and_clips_within_width(self):
        # 좁은 창: 메뉴는 남기고 일시를 먼저 지키며 버전은 뺐다가, 자리가 없으면 클립한다
        for width in (30, 40, 50, 60, 78, 80):
            lines = _plain(self._render(width, 24, True))
            for ln in lines:
                self.assertLessEqual(tui._disp_width(ln), width, (width, ln))
            header = lines[0]
            self.assertIn("File", header)
            if width >= 50:
                self.assertRegex(header, r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")
            if width < 78:
                self.assertNotIn(VERSION, header)
            if width >= 78:
                self.assertIn(VERSION, header)

    def test_status_bar_fields_and_hint(self):
        lines = _plain(self._render(120, 24, True, hint="r:refresh"))
        status = lines[-1]
        for needle in ("◀/▶ 전환", f"1-{min(9, len(tui.APP_SHELL_TABS))} 탭", "LISTENING", "ega", "builtin", "r:refresh"):
            self.assertIn(needle, status)
        # TUI 숫자키는 1~9만 동작한다: 11탭 전체를 안내하지 않는다
        self.assertNotIn("1-11 탭", status)
        self.assertRegex(status, r"\b\d{2}:\d{2}\b")
        self.assertEqual(tui._disp_width(lines[-1]), 120)
        # 좁은 폭에서도 안전 클립(넘침 0)
        narrow = _plain(self._render(40, 24, True, hint="x" * 200))[-1]
        self.assertLessEqual(tui._disp_width(narrow), 40)

    def test_body_inserted_exactly_content_height(self):
        long_lines = ["B" * 500 for _ in range(100)]
        for show_menu, expected_h in ((False, 22), (True, 21)):
            frame = self._render(80, 24, show_menu, body_lines=long_lines)
            lines = frame.split("\n")
            self.assertEqual(len(lines), 24)
            top = 2 if show_menu else 1
            content = lines[top:top + expected_h]
            self.assertEqual(len(content), expected_h)
            for ln in content:
                self.assertEqual(tui._disp_width(ln), 80)
            # 짧은 본문은 남는 줄을 빈 줄로 채운다
            short = self._render(80, 24, show_menu, body_lines=["only-one"]).split("\n")
            self.assertEqual(short[top], "only-one")
            self.assertEqual(short[top + 1], "")
            self.assertEqual(len(short), 24)

    def test_theme_colors_applied_when_color_on(self):
        frame = self._render(100, 24, True, color=True, active_view="nexus", theme="ega")
        self.assertIn("\x1b[", frame)
        self.assertIn("48;2;0;0;170", frame)  # ega sel_bg
        plain = _plain(frame)
        self.assertIn("[Nexus]", plain[1])
        self.assertLessEqual(max(tui._disp_width(ln) for ln in plain), 100)

    def test_all_themes_render(self):
        for theme in core.THEME_NAMES:
            lines = _plain(self._render(80, 24, True, color=True, theme=theme))
            self.assertIn(theme, lines[-1])


class GetTuiShellConfigTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def _write(self, data, name="tray-config.json"):
        path = self.tmp / name
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return str(path)

    def test_defaults_menu_bar_true(self):
        self.assertEqual(core.DEFAULT_TUI_SHELL,
                         {"menuBar": True, "tabBar": True, "statusBar": True})
        self.assertEqual(core.get_tui_shell_config(str(self.tmp / "absent.json")),
                         core.DEFAULT_TUI_SHELL)
        for raw in ("not json", "[]", json.dumps({"services": []}),
                    json.dumps({"tui": "oops"}), json.dumps({"tui": {"shell": []}})):
            with self.subTest(raw=raw):
                self.assertEqual(core.get_tui_shell_config(self._write(raw)),
                                 core.DEFAULT_TUI_SHELL)

    def test_partial_override_and_invalid_value_fallback(self):
        path = self._write({"tui": {"shell": {"menuBar": False}}})
        self.assertEqual(core.get_tui_shell_config(path),
                         {"menuBar": False, "tabBar": True, "statusBar": True})
        path = self._write({"tui": {"shell": {"menuBar": "no", "tabBar": 0, "statusBar": False}}})
        self.assertEqual(core.get_tui_shell_config(path),
                         {"menuBar": True, "tabBar": True, "statusBar": False})

    def test_base_dir_resolves_tray_config_json(self):
        self._write({"tui": {"shell": {"menuBar": False, "statusBar": False}}})
        self.assertEqual(core.get_tui_shell_config(base_dir=str(self.tmp)),
                         {"menuBar": False, "tabBar": True, "statusBar": False})

    def test_repo_tray_config_declares_shell_true(self):
        cfg = json.loads((HERE / "tray-config.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(cfg["tui"]["shell"],
                         {"menuBar": True, "tabBar": True, "statusBar": True})
        self.assertEqual(core.get_tui_shell_config(str(HERE / "tray-config.json")),
                         {"menuBar": True, "tabBar": True, "statusBar": True})

    def test_get_tui_settings_includes_shell(self):
        path = self._write({"tui": {"theme": "ega", "rain": False,
                                    "shell": {"menuBar": False}}})
        data = core.get_tui_settings(config_path=path)
        self.assertEqual(data["shell"],
                         {"menuBar": False, "tabBar": True, "statusBar": True})


class ReadmeAndWiringTest(unittest.TestCase):
    def test_readme_documents_app_shell(self):
        readme = (HERE / "README.md").read_text(encoding="utf-8")
        for needle in ("공통 앱 쉘 (3단 / 확장형 4단)", "app_shell_layout", "render_app_shell",
                       "app_shell_click_tab", "tui.shell.menuBar", "3단", "4단",
                       "menuBar: true", "menuBar: false"):
            self.assertIn(needle, readme)

    def test_run_tui_wires_shell(self):
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        for needle in ("core.get_tui_shell_config(", "app_shell_layout(", "render_app_shell(",
                       "app_shell_click_tab(", "_switch_tab_view("):
            self.assertIn(needle, src)


if __name__ == "__main__":
    unittest.main()
