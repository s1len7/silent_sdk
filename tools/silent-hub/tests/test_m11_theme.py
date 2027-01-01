# M11 테마 적용 테스트: TUI(tui_m11.py)·웹(page.css/page_m11.js)의 크롬·패널·헤더·상태줄이
# 활성 테마를 따르고, 파일명 확장자색은 오리지널 Mdir III 색을 그대로 유지하는지 검사한다.
import json
import os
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
import web.tui_page as tui_page  # noqa: E402
from page_source import page_source  # noqa: E402

EGA_16 = set(core.EGA_16)
EXT_EXPECT = {
    "README.md": "#00AAAA",
    "run.exe": "#55FF55",
    "make.bat": "#FFFF55",
    "docs": "#AA5500",
}


def _rgb(hex_color):
    text = hex_color.lstrip("#")
    return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))


def _fg_by_char(frame):
    """ANSI 프레임에서 보이는 글자마다 그 순간의 전경색 RGB(없으면 None)를 돌려준다."""
    plain, colors = [], []
    fg = None
    for token in re.split(r"(\x1b\[[0-9;]*m)", frame):
        match = re.match(r"^\x1b\[([0-9;]*)m$", token)
        if match:
            codes = [int(c) for c in match.group(1).split(";") if c != ""]
            i = 0
            while i < len(codes):
                code = codes[i]
                if code == 0:
                    fg = None
                elif code == 38 and i + 4 < len(codes) and codes[i + 1] == 2:
                    fg = tuple(codes[i + 2:i + 5])
                    i += 4
                elif code == 48 and i + 4 < len(codes) and codes[i + 1] == 2:
                    i += 4  # 배경색은 건너뛴다
                i += 1
            continue
        plain.append(token)
        colors.extend([fg] * len(token))
    return "".join(plain), colors


def _all_rgb(frame):
    found = set()
    for r, g, b in re.findall(r"(?:38|48);2;(\d+);(\d+);(\d+)", frame):
        found.add((int(r), int(g), int(b)))
    return found


class M11ThemeTuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name) / "repo"
        (root / "docs").mkdir(parents=True)
        (root / "README.md").write_text("readme", encoding="utf-8")
        (root / "run.exe").write_bytes(b"x")
        (root / "make.bat").write_bytes(b"y")
        cls.listing = tui_page.m11_listing("", root=str(root))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _frame(self, theme, **kwargs):
        opts = dict(width=120, height=20, cursor=0, theme=theme, color=True)
        opts.update(kwargs)
        return tui.render_m11_frame(self.listing, **opts)

    def test_chrome_status_and_menu_follow_active_theme(self):
        frames = {name: self._frame(name) for name in core.THEME_NAMES}
        codes = {name: set(tui.ANSI_RE.findall(frame)) for name, frame in frames.items()}
        for a, b in ((("crt-green"), "ega"), ("ega", "codec"), ("crt-green", "codec")):
            self.assertNotEqual(codes[a], codes[b], f"{a} vs {b} M11 크롬 색이 같다")
        for name, frame in frames.items():
            pal = core.THEMES[name]
            rgb = _all_rgb(frame)
            for role in ("top_bg", "sel_bg", "label_bg", "accent", "border_bright", "text_dim"):
                self.assertIn(tuple(pal[role]), rgb, f"{name} {role} 색이 M11 프레임에 없다")
            # 상태줄(sel_bg 배경 + sel_fg 글자)이 실제로 그려진다
            self.assertIn("48;2;%d;%d;%d;38;2;%d;%d;%d;1" % (pal["sel_bg"] + pal["sel_fg"]), frame)

    def test_file_extension_colors_stay_original_mdir_iii_in_every_theme(self):
        names = [e["name"] for e in self.listing["entries"]]
        for name in core.THEME_NAMES:
            for label, hex_color in EXT_EXPECT.items():
                # 단일 창 그리드에서는 커서 행이 선택 막대로 칠해지므로 다른 행을 커서로 두고 색을 본다
                other = next(i for i, n in enumerate(names) if n != label)
                plain, colors = _fg_by_char(self._frame(name, cursor=other))
                idx = plain.rindex(label)
                self.assertEqual(colors[idx], _rgb(hex_color),
                                 f"{name}: '{label}' 확장자색이 오리지널 Mdir III 색과 다르다")

    def test_ega_theme_only_uses_ibm_ega_16_colors(self):
        frame = self._frame("ega")
        outside = sorted(c for c in _all_rgb(frame) if c not in EGA_16)
        self.assertEqual(outside, [], f"ega M11에 EGA 16색 밖 색: {outside}")

    def test_cursor_mark_and_highlight_only_on_cursor_row(self):
        for theme in core.THEME_NAMES:
            frame = self._frame(theme, cursor=1)
            plain = tui.ANSI_RE.sub("", frame)
            self.assertEqual(plain.count("▸"), 1, f"{theme}: 커서 표시가 한 행에만 있어야 한다")
            lines = plain.split("\n")
            mark_rows = [ln for ln in lines if "▸" in ln]
            cursor_name = self.listing["entries"][1]["name"]
            self.assertIn(cursor_name, mark_rows[0])
            # 커서 행만 sel_bg/sel_fg 선택 막대가 칠해진다
            pal = core.THEMES[theme]
            cursor_code = "48;2;%d;%d;%d;38;2;%d;%d;%d;1" % (pal["sel_bg"] + pal["sel_fg"])
            cursor_lines = [ln for ln in frame.split("\n") if "▸" in ln]
            self.assertEqual(len(cursor_lines), 1, f"{theme}: 커서 표시가 한 행에만")
            self.assertIn(cursor_code, cursor_lines[0])
            # 커서가 아닌 다른 파일 행은 선택 막대로 칠해지지 않는다
            other_name = next(e["name"] for e in self.listing["entries"] if e["name"] != cursor_name)
            other_line = next(ln for ln in frame.split("\n") if other_name in tui.ANSI_RE.sub("", ln))
            self.assertNotIn(cursor_code, other_line)

    def test_color_off_stays_plain_and_within_width(self):
        for width, height in ((120, 20), (78, 16), (60, 14), (40, 12)):
            frame = self._frame("codec", width=width, height=height, color=False)
            self.assertNotIn("\x1b[", frame)
            lines = frame.split("\n")
            self.assertEqual(len(lines), height)
            for line in lines:
                self.assertLessEqual(tui._disp_width(line), width)
            self.assertIn("M11", frame)
            self.assertIn("README", frame)

    def test_theme_change_through_slash_command_rerenders_m11(self):
        # /theme 슬래시 명령은 run_tui에서 active_theme을 바꾸고 render_m11_frame(theme=active_theme)에 전달된다
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        block = src[src.index("body = render_m11_frame("):]
        block = block[:block.index(")", block.index("theme="))]
        self.assertIn("theme=active_theme", block)


class M11ThemeWebTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = Path(self.tmp.name) / "tray-config.json"
        self.config.write_text(json.dumps({
            "appName": "silent-hub", "services": [],
            "tui": {"theme": "codec"},
        }), encoding="utf-8")

    def _ss(self):
        html = tui_page.page_html(8777, str(self.config))
        idx = html.index("SS = ") + len("SS = ")
        ss, _ = json.JSONDecoder().raw_decode(html[idx:])
        return html, ss

    def test_page_injects_active_theme_palette(self):
        _, ss = self._ss()
        self.assertEqual(ss["themeName"], "codec")
        self.assertEqual(ss["themePalette"], json.loads(json.dumps(core.get_theme_palette("codec"))))
        self.assertIn("applyThemePalette(SS.themePalette)", page_source())

    def test_settings_bundle_carries_palette_for_live_theme_switch(self):
        data = core.get_tui_settings(config_path=str(self.config))
        self.assertEqual(data["palette"], core.get_theme_palette("codec"))
        saved = core.save_tui_settings({"theme": "ega"}, config_path=str(self.config))
        self.assertEqual(saved["palette"], core.get_theme_palette("ega"))

    def test_css_chrome_uses_theme_variables_not_fixed_vga_colors(self):
        css = (HERE / "web" / "page.css").read_text(encoding="utf-8")
        m11_css = css[css.index("#m11 {"):]
        for var in ("--m11-bg", "--m11-top-bg", "--m11-border", "--m11-border-bright",
                    "--m11-accent", "--m11-status-bg", "--m11-status-fg",
                    "--m11-menu-bg", "--m11-menu-fg", "--m11-key", "--m11-sel-bg", "--m11-sel-fg",
                    "--m11-text-dim", "--m11-text-bright"):
            self.assertIn(var, m11_css, var)
        self.assertIn(".m11top { background:var(--m11-top-bg); color:var(--m11-top-fg)", m11_css)
        self.assertIn(".m11panels { display:flex; overflow-x:auto; background:var(--m11-bg)", m11_css)
        self.assertIn(".m11panel { flex:1 1 0; min-width:46ch; display:flex; flex-direction:column; background:var(--m11-bg); }", m11_css)
        self.assertIn(".m11status { background:var(--m11-status-bg); color:var(--m11-status-fg)", m11_css)
        self.assertIn(".m11menu { background:var(--m11-menu-bg); color:var(--m11-menu-fg)", m11_css)
        self.assertIn(".m11menu .k { color:var(--m11-key)", m11_css)
        # 고정 Mdir III 크롬 색이 CSS에 남아 있지 않다
        for legacy in ("#0000AA", "background:#00AAAA", "background:#AAAAAA",
                       "background:#FF5555", "color:#55FFFF"):
            self.assertNotIn(legacy, m11_css, legacy)

    def test_js_applies_theme_palette_and_keeps_extension_colors(self):
        page = page_source()
        m11_js = (HERE / "web" / "page_m11.js").read_text(encoding="utf-8")
        self.assertIn("function applyThemePalette(pal)", m11_js)
        self.assertIn("--m11-border-bright", m11_js)
        self.assertIn("--m11-sel-bg", m11_js)
        self.assertIn("var(--m11-border-bright)", m11_js)
        self.assertIn("var(--m11-accent)", m11_js)
        self.assertIn("var(--m11-sel-bg);color:var(--m11-sel-fg)", m11_js)
        # 확장자색은 SS.m11(theme.ts 정본)에서 읽는 m11Color를 그대로 쓴다
        self.assertIn("function m11Color(entry)", m11_js)
        self.assertIn("(c.extColors || {})[String(entry.ext || '').toLowerCase()] || c.defaultFileColor", m11_js)
        # 테마 변경 경로(상단 셀렉트·Settings·첫 로딩)에서 팔레트를 다시 적용한다
        controls = (HERE / "web" / "page_controls.js").read_text(encoding="utf-8")
        settings = (HERE / "web" / "page_settings.js").read_text(encoding="utf-8")
        boot = (HERE / "web" / "page_boot.js").read_text(encoding="utf-8")
        self.assertIn("applyThemePalette(SS.themePalette)", controls)
        self.assertIn("applyThemePalette(SS.themePalette)", settings)
        self.assertIn("applyThemePalette(SS.themePalette)", boot)
        self.assertNotIn("#FF5555", m11_js)
        self.assertNotIn("const border = active ? '#55FFFF'", m11_js)


if __name__ == "__main__":
    unittest.main()
