"""Nexus 채팅창 높이 조절(경계선 드래그·/height·tui.chatHeight) 단위 테스트.

- tui.clamp_nexus_chat_height 최소/최대/리사이즈 안전
- nexus_chat_layout(chat_height=...) 반영·None 하위 호환
- nexus_chat_is_border_row 히트박스([_] 제외·최소화 제외)
- /height <N>·/높이 <N>·/height auto·/height reset 파싱
- core.get_tui_chat_height / save_tui_chat_height 원자적 저장·잘못된 값 거부
- README·웹(tui_page.py / monitor-server.py / page.html) 반영
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import core  # noqa: E402
import tui  # noqa: E402


def plain(frame):
    return [tui.ANSI_RE.sub("", ln) for ln in frame.split("\n")]


class ClampChatHeightTest(unittest.TestCase):
    def test_clamps_to_min_and_max(self):
        # 24줄 화면: 최대 24-6=18줄, 최소 4줄
        self.assertEqual(tui.clamp_nexus_chat_height(10, 24), 10)
        self.assertEqual(tui.clamp_nexus_chat_height(1, 24), 4)
        self.assertEqual(tui.clamp_nexus_chat_height(0, 24), 4)
        self.assertEqual(tui.clamp_nexus_chat_height(-5, 24), 4)
        self.assertEqual(tui.clamp_nexus_chat_height(18, 24), 18)
        self.assertEqual(tui.clamp_nexus_chat_height(30, 24), 18)
        # min_reserve_top을 바꾸면 최대값도 따라 바뀐다
        self.assertEqual(tui.clamp_nexus_chat_height(30, 24, min_reserve_top=10), 14)

    def test_resize_keeps_min_and_top_reserve(self):
        saved = 16
        for view_h in (12, 14, 18, 24, 30, 43, 60, 8, 5):
            h = tui.clamp_nexus_chat_height(saved, view_h)
            with self.subTest(view_h=view_h):
                self.assertGreaterEqual(h, tui.NEXUS_CHAT_MIN_HEIGHT)
                self.assertLessEqual(h, max(tui.NEXUS_CHAT_MIN_HEIGHT, view_h - 6))
                # VUI 상단 여유: 화면이 충분히 클 때는 최소 6줄이 남는다
                if view_h >= 10:
                    self.assertGreaterEqual(view_h - h, 6)
                self.assertLessEqual(h, max(1, view_h - 1))

    def test_bad_value_falls_back_to_min(self):
        self.assertEqual(tui.clamp_nexus_chat_height(None, 24), 4)
        self.assertEqual(tui.clamp_nexus_chat_height("abc", 24), 4)


class NexusLayoutWithChatHeightTest(unittest.TestCase):
    def test_none_keeps_legacy_auto_height(self):
        for w, h in ((78, 24), (100, 30), (40, 14), (132, 43)):
            lay = tui.nexus_chat_layout(w, h)
            self.assertEqual(lay["chat_h"], max(5, int(h * 0.24)))
            self.assertEqual(lay["chat_h"] + lay["vui_h"], h)
            self.assertEqual(lay["chat_top"], lay["vui_h"])

    def test_given_height_applied_and_clamped(self):
        lay = tui.nexus_chat_layout(78, 24, chat_height=10)
        self.assertEqual(lay["chat_h"], 10)
        self.assertEqual(lay["vui_h"], 14)
        self.assertEqual(lay["button_row"], 14)
        lay_hi = tui.nexus_chat_layout(78, 24, chat_height=99)
        self.assertEqual(lay_hi["chat_h"], 18)
        self.assertEqual(lay_hi["vui_h"], 6)
        lay_lo = tui.nexus_chat_layout(78, 24, chat_height=2)
        self.assertEqual(lay_lo["chat_h"], 4)
        # 최소화 중에는 1줄 바가 우선한다
        lay_min = tui.nexus_chat_layout(78, 24, minimized=True, chat_height=12)
        self.assertEqual(lay_min["chat_h"], 1)
        self.assertEqual(lay_min["vui_h"], 23)

    def test_render_uses_chat_height_and_stays_closed_box(self):
        w, h = 78, 24
        frame = tui.render_nexus_frame(width=w, height=h, color=False,
                                       chat_log=["a", "b", "c"], chat_input="hi",
                                       chat_height=10)
        lines = plain(frame)
        self.assertEqual(len(lines), h)
        lay = tui.nexus_chat_layout(w, h, chat_height=10)
        self.assertEqual(lines[lay["vui_h"]][0], "┌")
        self.assertIn("silent-tray chat", lines[lay["vui_h"]])
        self.assertTrue(lines[-1].startswith("└") and lines[-1].endswith("┘"))
        self.assertEqual(tui._disp_width(lines[-1]), w)
        # 최소 높이에서도 제목줄·입력줄·하단 테두리가 모두 들어간다
        small = plain(tui.render_nexus_frame(width=w, height=h, color=False,
                                             chat_log=["x"], chat_input="y",
                                             chat_height=tui.NEXUS_CHAT_MIN_HEIGHT))
        self.assertEqual(len(small), h)
        self.assertIn("silent> y", small[-2])
        self.assertTrue(small[-1].startswith("└"))
        # 최대 높이에서도 SYS 패널·버튼이 같은 레이아웃을 본다
        lay_max = tui.nexus_chat_layout(w, h, chat_height=18)
        slay = tui.nexus_sys_layout(w, h, chat_height=18)
        self.assertEqual(slay["vui_h"], lay_max["vui_h"])
        self.assertEqual(tui._disp_width(plain(tui.render_nexus_frame(
            width=w, height=h, color=False, chat_height=18, sys_info={
                "cpu_pct": 10, "ram_pct": 20, "disk_pct": 30}))[lay_max["button_row"]]), w)

    def test_drag_height_maps_row_to_chat_height(self):
        lay = tui.nexus_chat_layout(78, 24, chat_height=8)
        h = lay["height"]
        # 포인터가 현재 경계선 줄(0-based vui_h)에 있으면 현재 높이 그대로
        self.assertEqual(tui.nexus_chat_drag_height(lay["vui_h"], lay), 8)
        # 한 줄 위로 끌면 1줄 커지고, 아래로 끌면 줄어든다
        self.assertEqual(tui.nexus_chat_drag_height(lay["vui_h"] - 1, lay), 9)
        self.assertEqual(tui.nexus_chat_drag_height(lay["vui_h"] + 1, lay), 7)
        self.assertEqual(tui.nexus_chat_drag_height(0, lay), h - 6)
        self.assertEqual(tui.nexus_chat_drag_height(h - 1, lay), 4)


class BorderHitboxTest(unittest.TestCase):
    def test_border_row_excludes_minimize_button(self):
        w, h = 80, 24
        lay = tui.nexus_chat_layout(w, h, chat_height=10)
        row = lay["chat_top"]
        self.assertTrue(tui.nexus_chat_is_border_row(0, row, lay))
        self.assertTrue(tui.nexus_chat_is_border_row(lay["button_col"] - 1, row, lay))
        self.assertFalse(tui.nexus_chat_is_border_row(lay["button_col"], row, lay))
        self.assertFalse(tui.nexus_chat_is_border_row(lay["button_col"] + 1, row, lay))
        self.assertFalse(tui.nexus_chat_is_border_row(lay["button_col"] + 2, row, lay))
        self.assertTrue(tui.nexus_chat_is_border_row(lay["button_col"] + 3, row, lay))
        self.assertTrue(tui.nexus_chat_is_border_row(w - 1, row, lay))
        # 다른 줄은 경계선이 아니다
        self.assertFalse(tui.nexus_chat_is_border_row(0, row - 1, lay))
        self.assertFalse(tui.nexus_chat_is_border_row(0, row + 1, lay))
        self.assertFalse(tui.nexus_chat_is_border_row(-1, row, lay))
        self.assertFalse(tui.nexus_chat_is_border_row(w, row, lay))

    def test_minimized_bar_is_not_draggable(self):
        lay = tui.nexus_chat_layout(80, 24, minimized=True)
        self.assertFalse(tui.nexus_chat_is_border_row(0, lay["chat_top"], lay))
        self.assertFalse(tui.nexus_chat_is_border_row(0, lay["button_row"], lay))
        # 버튼 클릭은 기존대로 최소화/복원으로 동작한다
        self.assertEqual(tui.nexus_click_action(lay["button_col"] + 1, lay["button_row"] + 1,
                                                80, 24, True), "restore")


class HeightCommandTest(unittest.TestCase):
    def test_parse_number_auto_reset(self):
        self.assertEqual(tui.nexus_height_command("/height 10"), ("height", 10))
        self.assertEqual(tui.nexus_height_command("/높이 8"), ("height", 8))
        self.assertEqual(tui.nexus_height_command("  /HEIGHT   12 "), ("height", 12))
        self.assertEqual(tui.nexus_height_command("/height auto"), ("height", None))
        self.assertEqual(tui.nexus_height_command("/height reset"), ("height", None))
        self.assertEqual(tui.nexus_height_command("/높이 auto"), ("height", None))

    def test_invalid_and_non_commands(self):
        self.assertIsNone(tui.nexus_height_command("/help"))
        self.assertIsNone(tui.nexus_height_command("height 10"))
        self.assertIsNone(tui.nexus_height_command(""))
        self.assertEqual(tui.nexus_height_command("/height"), ("height", "invalid"))
        self.assertEqual(tui.nexus_height_command("/height abc"), ("height", "invalid"))
        self.assertEqual(tui.nexus_height_command("/height 3"), ("height", "invalid"))
        self.assertEqual(tui.nexus_height_command("/높이 -1"), ("height", "invalid"))
        self.assertEqual(tui.nexus_height_command("/height 4"), ("height", 4))

    def test_chat_command_and_handle_key(self):
        self.assertEqual(tui.nexus_chat_command("/height 10"), "height")
        self.assertEqual(tui.nexus_chat_command("/높이 8"), "height")
        self.assertEqual(tui.nexus_chat_command("/height auto"), "height")
        # 기존 명령은 그대로
        self.assertEqual(tui.nexus_chat_command("/monitor"), "monitor")
        self.assertEqual(tui.nexus_chat_command("/theme ega"), "theme")
        self.assertIsNone(tui.nexus_chat_command("/heightx 10"))

        r = tui.nexus_handle_key("enter", "/height 10", False, True, 80, 24)
        self.assertEqual(r["command"], "height")
        self.assertEqual(r["height"], 10)
        self.assertEqual(r["chat_input"], "")
        self.assertNotIn("send", r)
        r = tui.nexus_handle_key("enter", "/높이 auto", False, True, 80, 24)
        self.assertEqual(r["command"], "height")
        self.assertIsNone(r["height"])
        r = tui.nexus_handle_key("enter", "/height 2", False, True, 80, 24)
        self.assertEqual(r["height"], "invalid")


class ChatHeightConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "tray-config.json"
        self.path.write_text(json.dumps({
            "appName": "silent-tray",
            "tui": {"theme": "ega", "rain": False, "메모": "한글 보존"},
            "services": [{"name": "svc"}],
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def test_default_is_none_when_missing_file_or_key(self):
        self.assertIsNone(core.get_tui_chat_height(config_path=str(self.path)))
        missing = Path(self.tmp.name) / "absent.json"
        self.assertIsNone(core.get_tui_chat_height(config_path=str(missing)))
        self.assertEqual(core.DEFAULT_TUI_CHAT_HEIGHT, None)

    def test_save_and_get_roundtrip_is_atomic_and_keeps_others(self):
        self.assertEqual(core.save_tui_chat_height(12, config_path=str(self.path)), 12)
        self.assertEqual(core.get_tui_chat_height(config_path=str(self.path)), 12)
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(raw["tui"]["chatHeight"], 12)
        self.assertEqual(raw["tui"]["theme"], "ega")
        self.assertEqual(raw["tui"]["메모"], "한글 보존")
        self.assertEqual(raw["services"][0]["name"], "svc")
        self.assertFalse(self.path.with_suffix(".json.tmp").exists())
        # None 저장 = 자동 높이
        self.assertIsNone(core.save_tui_chat_height(None, config_path=str(self.path)))
        self.assertIsNone(core.get_tui_chat_height(config_path=str(self.path)))
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertIn("chatHeight", raw["tui"])
        self.assertIsNone(raw["tui"]["chatHeight"])
        # 최소값 경계
        self.assertEqual(core.save_tui_chat_height(4, config_path=str(self.path)), 4)
        self.assertEqual(core.get_tui_chat_height(config_path=str(self.path)), 4)

    def test_invalid_values_rejected_without_touching_file(self):
        core.save_tui_chat_height(10, config_path=str(self.path))
        before = self.path.read_text(encoding="utf-8")
        for bad in (3, 0, -2, 4.5, "10", True, False, [], {}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    core.save_tui_chat_height(bad, config_path=str(self.path))
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    def test_invalid_stored_value_reads_as_none(self):
        data = json.loads(self.path.read_text(encoding="utf-8"))
        for bad in (3, "12", True, 5.5):
            data["tui"]["chatHeight"] = bad
            self.path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            with self.subTest(bad=bad):
                self.assertIsNone(core.get_tui_chat_height(config_path=str(self.path)))

    def test_settings_bundle_carries_chat_height(self):
        data = core.get_tui_settings(config_path=str(self.path))
        self.assertIsNone(data["chatHeight"])
        out = core.save_tui_settings({"chatHeight": 9}, config_path=str(self.path))
        self.assertEqual(out["chatHeight"], 9)
        self.assertEqual(core.get_tui_chat_height(config_path=str(self.path)), 9)
        out = core.save_tui_settings({"chatHeight": None}, config_path=str(self.path))
        self.assertIsNone(out["chatHeight"])
        before = self.path.read_text(encoding="utf-8")
        for bad in ({"chatHeight": 2}, {"chatHeight": "9"}, {"chatHeight": True}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    core.save_tui_settings(bad, config_path=str(self.path))
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)


class MouseDragStateTest(unittest.TestCase):
    def setUp(self):
        tui._last_mouse.update(x=0, y=0, button=0, left_down=False)

    def test_sgr_press_drag_release_tracks_left_down_and_position(self):
        self.assertEqual(tui._parse_sgr_mouse("[<0;40;15M"), "click")
        self.assertTrue(tui.mouse_left_down())
        self.assertEqual(tui.last_mouse_position(), (40, 15))
        # 왼쪽 버튼 누른 채 이동(b=32)은 위치만 갱신하고 키 이벤트가 아니다
        self.assertEqual(tui._parse_sgr_mouse("[<32;40;12M"), "")
        self.assertEqual(tui.last_mouse_position(), (40, 12))
        self.assertTrue(tui.mouse_left_down())
        # 떼면 드래그 종료(위치는 유지)
        self.assertEqual(tui._parse_sgr_mouse("[<0;40;12m"), "")
        self.assertFalse(tui.mouse_left_down())
        self.assertEqual(tui.last_mouse_position(), (40, 12))

    def test_sgr_motion_without_press_is_ignored(self):
        self.assertEqual(tui._parse_sgr_mouse("[<32;10;10M"), "")
        self.assertEqual(tui.last_mouse_position(), (0, 0))
        self.assertFalse(tui.mouse_left_down())

    def test_sgr_release_does_not_move_last_position(self):
        self.assertEqual(tui._parse_sgr_mouse("[<0;70;20m"), "")
        self.assertEqual(tui.last_mouse_position(), (0, 0))

    def test_win_record_drag_updates_position(self):
        rec = tui._WinInputRecord()
        rec.EventType = tui.WIN_MOUSE_EVENT
        rec.Event.MouseEvent.dwMousePosition.X = 5
        rec.Event.MouseEvent.dwMousePosition.Y = 9
        rec.Event.MouseEvent.dwButtonState = tui.WIN_LEFT_BUTTON
        rec.Event.MouseEvent.dwEventFlags = 0
        self.assertEqual(tui._win_record_key(rec), "click")
        self.assertTrue(tui.mouse_left_down())
        self.assertEqual(tui.last_mouse_position(), (6, 10))
        rec.Event.MouseEvent.dwMousePosition.Y = 6
        rec.Event.MouseEvent.dwEventFlags = tui.WIN_MOUSE_MOVED
        self.assertIsNone(tui._win_record_key(rec))
        self.assertEqual(tui.last_mouse_position(), (6, 7))
        self.assertTrue(tui.mouse_left_down())
        rec.Event.MouseEvent.dwButtonState = 0
        rec.Event.MouseEvent.dwEventFlags = 0
        self.assertIsNone(tui._win_record_key(rec))
        self.assertFalse(tui.mouse_left_down())
        self.assertEqual(tui.last_mouse_position(), (6, 7))


class ChatHeightDocsAndWebParityTest(unittest.TestCase):
    def test_readme_documents_chat_height(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in ("tui.chatHeight", "/height <N>", "/높이 <N>", "/height auto",
                       "드래그", "clamp_nexus_chat_height"):
            self.assertIn(needle, readme)

    def test_tui_page_and_monitor_server_wire_chat_height(self):
        tui_page = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        server = (ROOT / "monitor-server.py").read_text(encoding="utf-8")
        self.assertIn("chat_height=chat_height", tui_page)
        self.assertIn("def nexus_button(width, height, minimized=False, chat_height=None)", tui_page)
        self.assertIn('query.get("ch")', server)
        self.assertIn("chat_height=chat_height", server)
        self.assertIn('"chatHeight"', server)
        self.assertIn("core.get_tui_chat_height", tui_page)

    def test_page_html_has_height_slash_drag_and_ch_param(self):
        page = (ROOT / "web" / "page.html").read_text(encoding="utf-8")
        for needle in ("nexusChatH", "q.set('ch'", "nexusBorderHit", "pointerdown",
                       "pointermove", "saveNexusChatH", "'/height'", "'/높이'",
                       "chatHeight", "clampNexusChatH"):
            self.assertIn(needle, page)
        # 외부 리소스는 그대로 (기존 xterm CDN 외 추가 없음)
        self.assertEqual(page.count("<script src="), 2)
        self.assertEqual(page.count("<link rel="), 1)

    def test_tui_page_render_accepts_chat_height(self):
        import web.tui_page as web_page
        out = web_page.render("nexus", 0, 78, 24, "IDLE", True, chat_input="hi",
                              chat_height=10, theme="crt-green")
        lines = [tui.ANSI_RE.sub("", ln) for ln in out.split("\n")]
        lay = tui.nexus_chat_layout(78, 24, chat_height=10)
        self.assertEqual(len(lines), 24)
        self.assertIn("silent-tray chat", lines[lay["vui_h"]])

    def test_run_tui_loads_and_saves_chat_height(self):
        text = (ROOT / "tui.py").read_text(encoding="utf-8")
        self.assertIn("core.get_tui_chat_height(config_path=config_path, base_dir=base_dir)", text)
        self.assertIn("core.save_tui_chat_height(chat_height, config_path=config_path)", text)
        self.assertIn("nexus_chat_is_border_row(", text)
        self.assertIn('r["command"] == "height"', text)
        self.assertIn("chat_height=chat_height", text)


if __name__ == "__main__":
    unittest.main()
