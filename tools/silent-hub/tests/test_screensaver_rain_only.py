"""스크린세이버 코드레인 전용화(오브 표시·오브 on/off 토글 제거) 회귀 테스트.

- render_screensaver_frame: 오브 없이 코드레인만 그린다(오브 글리프·색·인자 없음)
- render_vui_frame / render_nexus_frame: Nexus 메인 오브는 그대로 유지
- TUI: ss_show_orb 상태 변수·a/click 토글·힌트에서 오브 제거
- 웹: 오브 버튼·orb 쿼리·orb 상태·'a' 키 제거(TUI 정본과 같은 상태)
"""
import inspect
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core  # noqa: E402
import tui  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

# 코드레인 글리프에 없는 오브 전용 글자(코어 '@', 몸통 '~', 링 '·')
ORB_ONLY_GLYPHS = {"@", "~", "·"}
RAIN_CHARS = set(tui.RAIN_GLYPHS)


def plain(frame):
    return tui.ANSI_RE.sub("", frame)


class ScreensaverRainOnlyTest(unittest.TestCase):
    def test_screensaver_frame_has_no_orb_glyphs(self):
        for theme in core.THEME_NAMES:
            for state in ("IDLE", "LISTENING", "PROCESSING"):
                for frame_no in (0, 5, 37, 120):
                    frame = tui.render_screensaver_frame(
                        width=100, height=30, frame_no=frame_no, color=True,
                        voice_state=state, theme=theme)
                    body = "".join(plain(frame).split("\n")[1:-1])
                    self.assertFalse(set(body) & ORB_ONLY_GLYPHS,
                                     f"{theme}/{state}/{frame_no} still draws orb glyphs")

    def test_screensaver_frame_has_no_orb_colors(self):
        # crt-green 팔레트의 오브 전용 색(코레·몸통·링)이 스크린세이버에는 나오지 않는다
        orb_codes = {"38;2;240;255;240", "38;2;96;255;144", "38;2;56;214;104"}
        for state in ("IDLE", "LISTENING", "PROCESSING"):
            frame = tui.render_screensaver_frame(
                width=100, height=30, frame_no=5, color=True, voice_state=state)
            for code in orb_codes:
                self.assertNotIn(code, frame, f"{state} still draws orb color {code}")

    def test_screensaver_body_is_code_rain_only(self):
        # 첫 줄(시계)·마지막 줄(힌트)을 뺀 본문 글자는 전부 코드레인 글리프다
        frame = tui.render_screensaver_frame(width=100, height=30, frame_no=5, color=False)
        lines = frame.split("\n")
        body = "".join(lines[1:-1])
        chars = {c for c in body if c != " "}
        self.assertTrue(chars)
        self.assertTrue(chars <= RAIN_CHARS, sorted(chars - RAIN_CHARS))

    def test_screensaver_is_vui_renderer_with_orb_off(self):
        kw = dict(width=90, height=24, frame_no=7, color=True, voice_state="PROCESSING")
        self.assertEqual(tui.render_screensaver_frame(**kw),
                         tui.render_vui_frame(show_orb=False, **kw))

    def test_screensaver_frame_accepts_no_orb_toggle_arguments(self):
        params = inspect.signature(tui.render_screensaver_frame).parameters
        self.assertNotIn("show_orb", params)
        self.assertNotIn("voice_level", params)
        with self.assertRaises(TypeError):
            tui.render_screensaver_frame(width=80, height=24, show_orb=True)
        with self.assertRaises(TypeError):
            tui.render_screensaver_frame(width=80, height=24, voice_level=1.0)

    def test_hint_suffix_has_no_orb_key(self):
        self.assertEqual(tui.SS_HINT_SUFFIX, "[r]레인 [Esc]복귀")
        self.assertNotIn("오브", tui.SS_HINT_SUFFIX)
        # 코드레인 전용이라 상태 라벨만 바꾸던 [Space]상태 키도 힌트에서 뺐다
        self.assertNotIn("Space", tui.SS_HINT_SUFFIX)
        self.assertNotIn("상태", tui.SS_HINT_SUFFIX)
        frame = tui.render_screensaver_frame(width=120, height=30, frame_no=0, color=False)
        self.assertEqual(frame.splitlines()[-1].strip(), tui.SS_HINT_SUFFIX)


class NexusOrbKeptTest(unittest.TestCase):
    def test_vui_frame_still_draws_voice_reactive_orb(self):
        self.assertTrue(callable(tui.render_vui_frame))
        frame = tui.render_vui_frame(width=100, height=30, frame_no=5, color=True,
                                     voice_state="PROCESSING", show_orb=True, show_rain=False)
        self.assertIn("38;2;240;255;240", frame)  # crt-green orb_core
        self.assertIn("@", plain(frame))

    def test_nexus_frame_still_draws_orb_and_forwards_to_vui_renderer(self):
        frame = tui.render_nexus_frame(width=100, height=30, frame_no=5, color=True,
                                       voice_state="PROCESSING", chat_log=["hi"])
        self.assertIn("38;2;240;255;240", frame)
        self.assertIn("silent-hub chat", frame)
        with mock.patch.object(tui, "render_vui_frame", return_value="x") as rv:
            tui.render_nexus_frame(width=80, height=24, frame_no=3, color=False)
        self.assertTrue(rv.called)

    def test_nexus_frame_keeps_show_orb_parameter(self):
        hidden = tui.render_nexus_frame(width=100, height=30, frame_no=5, color=True,
                                        show_orb=False, chat_log=["hi"])
        self.assertNotIn("38;2;240;255;240", hidden)


class TuiOrbToggleRemovedTest(unittest.TestCase):
    def test_tui_has_no_orb_state_or_key_binding(self):
        src = (ROOT / "tui.py").read_text(encoding="utf-8")
        self.assertNotIn("ss_show_orb", src)
        self.assertNotIn('kl == "a" or key == "click"', src)
        self.assertNotIn("[a]오브", src)
        self.assertIn("render_screensaver_frame(", src)

    def test_tui_screensaver_branch_passes_no_orb_or_voice_level(self):
        src = (ROOT / "tui.py").read_text(encoding="utf-8")
        start = src.index("if screensaver:\n                ts = shutil.get_terminal_size")
        branch = src[start:src.index("screensaver = False", start)]
        self.assertIn("render_screensaver_frame(", branch)
        self.assertNotIn("show_orb", branch)
        self.assertNotIn("voice_level", branch)
        self.assertNotIn("resolve_voice_energy", branch)
        # 스크린세이버 분기는 r(레인)만 토글한다: Space/Enter 상태 전환과 voice_state_manual 제거
        self.assertIn('if kl == "r":', branch)
        self.assertNotIn('kl == "a"', branch)
        self.assertNotIn('key in (" ", "enter")', branch)
        self.assertNotIn("voice_state_manual", branch)
        self.assertNotIn("voice_state_idx =", branch)
        full_src = (ROOT / "tui.py").read_text(encoding="utf-8")
        self.assertNotIn("voice_state_manual", full_src)

    def test_tui_nexus_and_web_renderers_use_render_vui_frame(self):
        nexus_src = (ROOT / "tui_nexus.py").read_text(encoding="utf-8")
        self.assertIn("render_vui_frame", nexus_src)
        self.assertNotIn("render_screensaver_frame", nexus_src)


class WebOrbToggleRemovedTest(unittest.TestCase):
    def test_web_page_has_no_orb_button_state_or_key(self):
        page = tui_page.build_page_source()
        self.assertNotIn('id="orb"', page)
        self.assertNotIn("getElementById('orb')", page)
        self.assertNotIn("params.get('orb')", page)
        self.assertNotIn("orb: orb", page)
        self.assertNotIn("e.key === 'a' || e.key === 'A'", page)
        self.assertNotIn("orb", page)

    def test_server_and_web_renderer_have_no_orb_toggle(self):
        server_src = (ROOT / "monitor-server.py").read_text(encoding="utf-8")
        self.assertNotIn('query.get("orb")', server_src)
        page_src = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        self.assertNotIn("show_orb", page_src)
        self.assertNotIn('"orb":', page_src)
        self.assertNotIn("show_orb", inspect.signature(tui_page.render).parameters)

    def test_web_screensaver_render_is_rain_only_but_nexus_keeps_orb(self):
        ss = tui_page.render("screensaver", 5, 100, 30, "PROCESSING", show_rain=True)
        nexus = tui_page.render("nexus", 5, 100, 30, "PROCESSING")
        self.assertNotIn("@", plain(ss))
        for code in ("38;2;240;255;240", "38;2;96;255;144"):
            self.assertNotIn(code, ss)
        self.assertIn("@", plain(nexus))


if __name__ == "__main__":
    unittest.main()
