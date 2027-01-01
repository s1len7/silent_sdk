"""저사양용 코드레인 ON/OFF 토글(TUI·웹) 단위 테스트.

- render_screensaver_frame / render_nexus_frame show_rain 토글
- nexus_handle_key 의 /rain·/레인 명령과 블러 상태 r 키 토글
- 웹(/api/frame rain 파라미터, page.html 레인 버튼) 패리티
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tui  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

RAIN_COLOR_CODES = tuple(
    "38;2;%d;%d;%d" % tui.SS_COLORS[key] for key in ("rain_head", "rain_body", "rain_tail")
)
ORB_GLYPHS = set(tui.SS_GLYPHS.values())


def plain_lines(frame):
    return [tui.ANSI_RE.sub("", ln) for ln in frame.split("\n")]


class ScreensaverRainToggleTest(unittest.TestCase):
    def test_rain_off_has_no_rain_glyphs_or_colors(self):
        frame = tui.render_screensaver_frame(
            width=100, height=30, frame_no=5, color=True, voice_state="IDLE",
            show_rain=False,
        )
        for code in RAIN_COLOR_CODES:
            self.assertNotIn(code, frame)
        lines = plain_lines(frame)
        # 첫 줄(시계)·마지막 줄(힌트)을 뺀 본문은 전부 공백이다
        for ln in lines[1:-1]:
            self.assertEqual(ln.strip(), "", ln)

    def test_rain_off_keeps_orb_visible_only_in_vui(self):
        # 오브는 스크린세이버에는 없고 Nexus VUI(render_vui_frame)에만 있다
        frame = tui.render_vui_frame(
            width=100, height=30, frame_no=5, color=True, voice_state="PROCESSING",
            show_orb=True, show_rain=False,
        )
        # 오브 색은 남고 코드레인 색은 없다
        self.assertIn("38;2;240;255;240", frame)  # orb_core
        for code in RAIN_COLOR_CODES:
            self.assertNotIn(code, frame)
        lines = plain_lines(frame)
        body = "".join(lines[1:-1])
        chars = {c for c in body if c != " "}
        self.assertTrue(chars)
        self.assertTrue(chars <= ORB_GLYPHS, chars)

    def test_rain_on_vs_off_same_layout_less_ansi_when_off(self):
        common = dict(width=100, height=30, frame_no=5, color=True, voice_state="IDLE")
        on = tui.render_screensaver_frame(show_rain=True, **common)
        off = tui.render_screensaver_frame(show_rain=False, **common)
        for frame in (on, off):
            lines = plain_lines(frame)
            self.assertEqual(len(lines), 30)
            self.assertEqual(tui._disp_width(lines[0]), 100)
            self.assertEqual(lines[-1].strip(), tui.SS_HINT_SUFFIX)
        # 켜면 코드레인 색이 나오고, 끄면 ANSI 전송량이 줄어든다
        self.assertIn(RAIN_COLOR_CODES[0], on)
        self.assertNotIn(RAIN_COLOR_CODES[0], off)
        self.assertLess(len(off), len(on))

    def test_default_is_show_rain_true(self):
        # 기존 호출(인자 생략)은 코드레인이 켜진 상태와 같다
        default = tui.render_screensaver_frame(width=80, height=24, frame_no=3, color=True)
        explicit = tui.render_screensaver_frame(width=80, height=24, frame_no=3, color=True, show_rain=True)
        self.assertEqual(default, explicit)
        self.assertTrue(any(code in default for code in RAIN_COLOR_CODES))

    def test_hint_bar_mentions_rain_key(self):
        frame = tui.render_screensaver_frame(width=100, height=24, color=False)
        self.assertIn("[r]레인", frame.splitlines()[-1])


class NexusRainToggleTest(unittest.TestCase):
    def test_nexus_frame_rain_off_keeps_orb_and_chat_panel(self):
        frame = tui.render_nexus_frame(
            width=100, height=30, frame_no=5, color=True, voice_state="IDLE",
            show_orb=True, show_rain=False, chat_log=["hi"], chat_input="ab",
        )
        self.assertIn("silent-hub chat", frame)
        self.assertTrue(plain_lines(frame)[-1].startswith("└"))
        self.assertIn("38;2;240;255;240", frame)
        for code in RAIN_COLOR_CODES:
            self.assertNotIn(code, frame)
        self.assertEqual(len(plain_lines(frame)), 30)

    def test_nexus_frame_rain_on_passes_through(self):
        frame = tui.render_nexus_frame(
            width=100, height=30, frame_no=5, color=True, voice_state="IDLE",
            show_orb=False, show_rain=True, chat_log=["hi"], chat_input="",
        )
        self.assertIn(RAIN_COLOR_CODES[0], frame)
        self.assertNotIn("38;2;240;255;240", frame)

    def test_blur_collapses_chat_to_one_line_bar(self):
        frame = tui.render_nexus_frame(
            width=100, height=30, color=False, focused=False, chat_log=[], chat_input="",
        )
        lines = [tui.ANSI_RE.sub("", ln) for ln in frame.split("\n")]
        self.assertEqual(len(lines), 30)
        self.assertIn("[□]", lines[-1])
        self.assertFalse(any("silent>" in ln for ln in lines))


class NexusRainKeyTest(unittest.TestCase):
    def test_slash_commands_toggle_rain_without_sending(self):
        for cmd in ("/rain", "/레인", "/RAIN", "  /레인 "):
            r = tui.nexus_handle_key("enter", cmd, False, True, 80, 24)
            self.assertEqual(r["command"], "rain", cmd)
            self.assertEqual(r["chat_input"], "", cmd)
            self.assertNotIn("send", r)
            self.assertEqual(r["append"], [])

    def test_rain_command_helper(self):
        self.assertEqual(tui.nexus_chat_command("/rain"), "rain")
        self.assertEqual(tui.nexus_chat_command("/레인"), "rain")
        self.assertEqual(tui.nexus_chat_command("/monitor"), "monitor")
        self.assertIsNone(tui.nexus_chat_command("/unknown"))

    def test_blurred_r_key_toggles_rain(self):
        r = tui.nexus_handle_key("r", "", False, False, 80, 24)
        self.assertEqual(r["command"], "rain")
        self.assertFalse(r["focused"])
        # 한글 IME 상태의 ㄱ 도 같은 physical key 로 인식
        r = tui.nexus_handle_key("ㄱ", "", False, False, 80, 24)
        self.assertEqual(r["command"], "rain")
        # 최소화 상태도 포커스 해제와 같이 처리
        r = tui.nexus_handle_key("r", "", True, False, 80, 24)
        self.assertEqual(r["command"], "rain")

    def test_focused_r_is_typed_into_chat(self):
        r = tui.nexus_handle_key("r", "", False, True, 80, 24)
        self.assertEqual(r["chat_input"], "r")
        self.assertIsNone(r["command"])

    def test_blurred_m_still_monitor(self):
        r = tui.nexus_handle_key("m", "", False, False, 80, 24)
        self.assertEqual(r["command"], "monitor")


class RainToggleWiringTest(unittest.TestCase):
    def test_tui_run_loop_passes_show_rain(self):
        text = (ROOT / "tui.py").read_text(encoding="utf-8")
        # 저사양 코드레인 기본값은 tray-config.json tui.rain(core.get_tui_rain)이 정본이다
        self.assertIn("ss_show_rain = core.get_tui_rain(config_path=config_path, base_dir=base_dir)", text)
        self.assertIn("show_rain=ss_show_rain", text)
        self.assertIn('elif r["command"] == "rain":', text)
        # 스크린세이버 분기의 r(레인) 토글: Space/Enter 상태 전환을 없애 if kl == "r"로 시작한다
        start = text.index("if screensaver:\n")
        branch = text[start:text.index("screensaver = False", start)]
        self.assertIn('if kl == "r":', branch)
        self.assertIn("ss_show_rain = not ss_show_rain", branch)

    def test_tui_page_passes_show_rain(self):
        text = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        self.assertIn("show_rain=True", text)
        self.assertIn("show_rain=show_rain", text)
        # 실제 렌더에서도 rain 토글이 반영된다
        off = tui_page.render("screensaver", 5, 100, 30, "IDLE", show_rain=False)
        on = tui_page.render("screensaver", 5, 100, 30, "IDLE", show_rain=True)
        self.assertNotIn(RAIN_COLOR_CODES[0], off)
        self.assertIn(RAIN_COLOR_CODES[0], on)
        nexus_off = tui_page.render("nexus", 5, 100, 30, "IDLE", show_rain=False)
        self.assertIn("silent-hub chat", nexus_off)
        self.assertNotIn(RAIN_COLOR_CODES[0], nexus_off)

    def test_monitor_server_parses_rain_query(self):
        text = (ROOT / "monitor-server.py").read_text(encoding="utf-8")
        self.assertIn('query.get("rain")', text)
        self.assertIn("show_rain=show_rain", text)

    def test_page_html_has_rain_button_and_param(self):
        page = tui_page.build_page_source()
        self.assertIn('<button id="rain" class="on">레인</button>', page)
        self.assertIn("params.get('rain') !== '0'", page)
        self.assertIn("SS.rain !== false", page)
        self.assertIn("id=\"setRain\"", page)
        self.assertIn("rain: rain ? '1' : '0'", page)
        self.assertIn("document.getElementById('rain').onclick", page)
        self.assertIn("document.getElementById('rain').classList.toggle('on', rain)", page)
        self.assertIn("e.key === 'r' || e.key === 'R'", page)
        # 오브 토글은 없어졌고 레인 버튼 다음이 움직임 버튼이다
        self.assertNotIn('id="orb"', page)
        self.assertNotIn("orb", page)
        self.assertLess(page.index('id="rain"'), page.index('id="drift"'))


if __name__ == "__main__":
    unittest.main()
