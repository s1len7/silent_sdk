"""Nexus 채팅창 최소화·복원([_] ↔ [□]) 단위 테스트.

tui.py의 레이아웃·히트박스·렌더·마우스 파싱·상태 전이와
웹 패리티(tui_page.py / page.html) 연결부를 확인한다.
"""
import io
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tui  # noqa: E402


def plain(frame):
    return [tui.ANSI_RE.sub("", ln) for ln in frame.split("\n")]


class NexusMinimizeRenderTest(unittest.TestCase):
    def test_full_frame_has_minimize_button_on_top_right(self):
        w, h = 78, 24
        frame = tui.render_nexus_frame(width=w, height=h, color=False,
                                       chat_log=["hello"], chat_input="ab")
        lines = plain(frame)
        lay = tui.nexus_chat_layout(w, h, minimized=False)
        self.assertEqual(len(lines), h)
        self.assertEqual(lay["chat_h"] + lay["vui_h"], h)
        head = lines[lay["button_row"]]
        self.assertEqual(tui._disp_width(head), w)
        col = lay["button_col"]
        self.assertEqual(head[col:col + 3], "[_]")
        self.assertEqual(head[-2:], "─┐")
        self.assertEqual(head[0], "┌")
        self.assertIn("silent-tray chat", head)
        # 버튼은 채팅창(제목줄)의 오른쪽 상단에 있다
        self.assertEqual(lay["button_row"], lay["vui_h"])
        self.assertGreater(col, w // 2)
        # 채팅 본문은 그대로 보이고 테두리가 닫혀 있다
        self.assertTrue(lines[-1].startswith("└") and lines[-1].endswith("┘"))
        self.assertTrue(any("hello" in ln for ln in lines[lay["button_row"] + 1:]))

    def test_click_on_button_hits_only_its_cells(self):
        w, h = 100, 30
        lay = tui.nexus_chat_layout(w, h, minimized=False)
        row1 = lay["button_row"] + 1  # 터미널 좌표는 1-based
        for col0 in range(lay["button_col"], lay["button_col"] + lay["button_w"]):
            self.assertEqual(tui.nexus_click_action(col0 + 1, row1, w, h, False), "minimize")
        self.assertIsNone(tui.nexus_click_action(lay["button_col"], row1, w, h, False))
        self.assertIsNone(tui.nexus_click_action(lay["button_col"] + 4, row1, w, h, False))
        self.assertIsNone(tui.nexus_click_action(lay["button_col"] + 1, row1 - 1, w, h, False))
        self.assertIsNone(tui.nexus_click_action(lay["button_col"] + 1, row1 + 1, w, h, False))

    def test_minimized_frame_is_single_bar_with_restore_button(self):
        w, h = 78, 24
        frame = tui.render_nexus_frame(width=w, height=h, color=False,
                                       chat_log=["hello"], chat_input="ab",
                                       minimized=True)
        lines = plain(frame)
        lay = tui.nexus_chat_layout(w, h, minimized=True)
        self.assertEqual(len(lines), h)
        self.assertEqual(lay["chat_h"], 1)
        self.assertEqual(lay["vui_h"], h - 1)
        bar = lines[-1]
        self.assertEqual(tui._disp_width(bar), w)
        self.assertEqual(bar[0], "┌")
        self.assertIn("[□]", bar)
        self.assertEqual(bar[-2:], "─┐")
        self.assertNotIn("[_]", bar)
        # 최소화하면 채팅 입력줄·본문은 사라지고 VUI가 화면을 채운다
        self.assertFalse(any("silent>" in ln for ln in lines))
        self.assertFalse(any(ln.startswith("└") for ln in lines))

    def test_restore_click_returns_to_original_full_size(self):
        w, h = 90, 28
        full = tui.render_nexus_frame(width=w, height=h, color=False,
                                      chat_log=["a", "b"], chat_input="hi")
        mini = tui.render_nexus_frame(width=w, height=h, color=False,
                                      chat_log=["a", "b"], chat_input="hi",
                                      minimized=True)
        restored = tui.render_nexus_frame(width=w, height=h, color=False,
                                          chat_log=["a", "b"], chat_input="hi")
        self.assertEqual(full, restored)
        self.assertNotEqual(full, mini)
        self.assertEqual(len(plain(restored)), h)
        lay_m = tui.nexus_chat_layout(w, h, minimized=True)
        self.assertEqual(tui.nexus_click_action(lay_m["button_col"] + 1, lay_m["button_row"] + 1,
                                                w, h, True), "restore")
        # 최소화 상태에서는 채팅창 원래 높이와 다른 높이의 바가 버튼 줄이다
        lay_f = tui.nexus_chat_layout(w, h, minimized=False)
        self.assertNotEqual(lay_m["button_row"], lay_f["button_row"])

    def test_key_and_click_state_transitions(self):
        w, h = 80, 24
        lay_f = tui.nexus_chat_layout(w, h, minimized=False)
        lay_m = tui.nexus_chat_layout(w, h, minimized=True)
        # Tab: 최소화하면 포커스 해제, 복원하면 채팅 포커스
        self.assertEqual(tui.nexus_apply_input("tab", False, True, w, h), (True, False))
        self.assertEqual(tui.nexus_apply_input("tab", True, False, w, h), (False, True))
        # [_] 클릭 → 최소화 + 블러
        self.assertEqual(tui.nexus_apply_input("click", False, True, w, h,
                                               lay_f["button_col"] + 1, lay_f["button_row"] + 1),
                         (True, False))
        # [□] 클릭 → 복원 + 포커스
        self.assertEqual(tui.nexus_apply_input("click", True, False, w, h,
                                               lay_m["button_col"] + 1, lay_m["button_row"] + 1),
                         (False, True))
        # 버튼 밖 VUI 클릭은 포커스를 해제하고 상태를 바꾸지 않는다
        self.assertEqual(tui.nexus_apply_input("click", False, True, w, h, 1, 1), (False, False))
        self.assertEqual(tui.nexus_apply_input("click", True, False, w, h, 1, 1), (True, False))

    def test_default_focus_and_blur_visual_difference(self):
        w, h = 78, 24
        focused = tui.render_nexus_frame(width=w, height=h, color=False,
                                         chat_log=["hello"], chat_input="ab", focused=True)
        blurred = tui.render_nexus_frame(width=w, height=h, color=False,
                                         chat_log=["hello"], chat_input="ab", focused=False)
        # 기본값은 포커스 상태 (기존 동작 유지)
        default = tui.render_nexus_frame(width=w, height=h, color=False,
                                         chat_log=["hello"], chat_input="ab")
        self.assertEqual(default, focused)
        fl, bl = plain(focused), plain(blurred)
        self.assertIn("silent> ab▌", fl[-2])
        self.assertNotIn("▌", bl[-2])
        self.assertIn("silent> ab", bl[-2])
        self.assertIn("m", bl[-2])
        self.assertIn("모니터", bl[-2])
        self.assertIn("포커스", bl[-2])
        # 포커스 해제 상태에서도 채팅 내용과 크기·버튼은 그대로
        self.assertEqual(len(fl), len(bl))
        self.assertEqual(tui._disp_width(fl[tui.nexus_chat_layout(w, h)["button_row"]]),
                         tui._disp_width(bl[tui.nexus_chat_layout(w, h)["button_row"]]))
        self.assertIn("[_]", bl[tui.nexus_chat_layout(w, h)["button_row"]])

    def test_click_inside_chat_refocuses_and_outside_blurs(self):
        w, h = 80, 24
        lay = tui.nexus_chat_layout(w, h, minimized=False)
        chat_col = 5
        inside_y = lay["chat_h"] + lay["vui_h"] - 1  # 1-based 마지막 줄
        outside_y = 3
        self.assertEqual(tui.nexus_click_target(chat_col, inside_y, w, h), "chat")
        self.assertEqual(tui.nexus_click_target(chat_col, lay["button_row"] + 1, w, h), "chat")
        self.assertEqual(tui.nexus_click_target(chat_col, outside_y, w, h), "outside")
        # 포커스 중 바깥 클릭 → 블러, 다시 안쪽 클릭 → 포커스
        m, f = tui.nexus_apply_input("click", False, True, w, h, chat_col, outside_y)
        self.assertEqual((m, f), (False, False))
        m, f = tui.nexus_apply_input("click", m, f, w, h, chat_col, inside_y)
        self.assertEqual((m, f), (False, True))
        # 최소화된 바 안쪽 클릭 → 복원 + 포커스
        lay_m = tui.nexus_chat_layout(w, h, minimized=True)
        m, f = tui.nexus_apply_input("click", True, False, w, h, chat_col, lay_m["button_row"] + 1)
        self.assertEqual((m, f), (False, True))

    def test_slash_monitor_commands_and_aliases(self):
        for cmd in ("/monitor", "/mon", "/모니터", "/MONITOR", "/Monitor", " /mon "):
            self.assertEqual(tui.nexus_chat_command(cmd), "monitor", cmd)
        for other in ("", "/help", "/monitorx", "monitor", "hello /monitor"):
            self.assertIsNone(tui.nexus_chat_command(other), other)

    def test_handle_key_monitor_command_clears_input(self):
        w, h = 80, 24
        for cmd in ("/monitor", "/mon", "/모니터"):
            r = tui.nexus_handle_key("enter", cmd, False, True, w, h)
            self.assertEqual(r["command"], "monitor")
            self.assertEqual(r["chat_input"], "")
            self.assertEqual(r["append"], [])
        # 알 수 없는 /명령은 기존처럼 채팅으로 에코된다
        r = tui.nexus_handle_key("enter", "/unknown", False, True, w, h)
        self.assertIsNone(r["command"])
        self.assertEqual(r["chat_input"], "")
        self.assertEqual(len(r["append"]), 2)
        self.assertIn("/unknown", r["append"][0])

    def test_focused_typing_vs_blurred_m_shortcut(self):
        w, h = 80, 24
        # 포커스 상태에서는 m이 일반 타이핑으로 입력되고 화면 이동하지 않는다
        r = tui.nexus_handle_key("m", "", False, True, w, h)
        self.assertEqual(r["chat_input"], "m")
        self.assertIsNone(r["command"])
        # '모'도 타이핑(한글 자모 음역 아님): 포커스 중에는 명령·단축키로 가로채지 않는다
        r = tui.nexus_handle_key("모", "", False, True, w, h)
        self.assertEqual(r["chat_input"], "모")
        self.assertIsNone(r["command"])
        # 포커스 해제 상태에서는 m이 모니터 화면 바로가기
        r = tui.nexus_handle_key("m", "", False, False, w, h)
        self.assertEqual(r["command"], "monitor")
        self.assertEqual(r["chat_input"], "")
        # 최소화 상태(항상 블러)에서도 m 모니터 이동, 일반 문자는 입력되지 않는다
        r = tui.nexus_handle_key("m", "", True, False, w, h)
        self.assertEqual(r["command"], "monitor")
        r = tui.nexus_handle_key("a", "", True, False, w, h)
        self.assertIsNone(r["command"])
        self.assertEqual(r["chat_input"], "")
        # esc는 포커스 여부와 무관하게 기존처럼 nexus 종료
        self.assertEqual(tui.nexus_handle_key("esc", "", False, True, w, h)["command"], "exit")

    def test_handle_key_click_minimize_and_restore(self):
        w, h = 80, 24
        lay_f = tui.nexus_chat_layout(w, h, minimized=False)
        lay_m = tui.nexus_chat_layout(w, h, minimized=True)
        r = tui.nexus_handle_key("click", "", False, True, w, h,
                                 lay_f["button_col"] + 1, lay_f["button_row"] + 1)
        self.assertEqual((r["minimized"], r["focused"]), (True, False))
        r = tui.nexus_handle_key("click", "", r["minimized"], r["focused"], w, h,
                                 lay_m["button_col"] + 1, lay_m["button_row"] + 1)
        self.assertEqual((r["minimized"], r["focused"]), (False, True))

    def test_resize_keeps_layout_and_hitbox_aligned(self):
        sizes = [(36, 12), (37, 13), (40, 14), (60, 18), (78, 24), (79, 22),
                 (100, 30), (132, 43), (200, 60)]
        for w, h in sizes:
            for minimized in (False, True):
                frame = tui.render_nexus_frame(width=w, height=h, color=False,
                                               chat_log=["log"], chat_input="x",
                                               minimized=minimized)
                lines = plain(frame)
                lay = tui.nexus_chat_layout(w, h, minimized)
                with self.subTest(w=w, h=h, minimized=minimized):
                    self.assertEqual(len(lines), h)
                    self.assertTrue(all(tui._disp_width(ln) <= w for ln in lines))
                    row_line = lines[lay["button_row"]]
                    self.assertEqual(tui._disp_width(row_line), w)
                    label = "[□]" if minimized else "[_]"
                    self.assertIn(label, row_line)
                    action = "restore" if minimized else "minimize"
                    self.assertEqual(
                        tui.nexus_click_action(lay["button_col"] + 1, lay["button_row"] + 1,
                                               w, h, minimized), action)

    def test_color_frame_keeps_button_text(self):
        frame = tui.render_nexus_frame(width=78, height=24, color=True,
                                       chat_log=["hello"], minimized=True)
        text = tui.ANSI_RE.sub("", frame.split("\n")[-1])
        self.assertIn("[□]", text)
        self.assertIn("\x1b[", frame)


class NexusMouseInputTest(unittest.TestCase):
    def setUp(self):
        tui._last_mouse.update(x=0, y=0, button=0)

    def test_parse_sgr_left_press_records_position(self):
        self.assertEqual(tui._parse_sgr_mouse("[<0;70;20M"), "click")
        self.assertEqual(tui.last_mouse_position(), (70, 20))

    def test_parse_sgr_ignores_release_wheel_and_other_buttons(self):
        self.assertEqual(tui._parse_sgr_mouse("[<0;70;20m"), "")
        self.assertEqual(tui._parse_sgr_mouse("[<64;10;10M"), "")
        self.assertEqual(tui._parse_sgr_mouse("[<2;10;10M"), "")
        self.assertEqual(tui._parse_sgr_mouse("[<garbageM"), "")
        self.assertEqual(tui.last_mouse_position(), (0, 0))

    @unittest.skipIf(os.name == "nt", "POSIX 파이프로 _read_key 검사")
    def test_read_key_posix_mouse_and_tab(self):
        def feed(raw):
            r, w = os.pipe()
            os.write(w, raw)
            os.close(w)

            class FakeStdin:
                def fileno(self):
                    return r

                def read(self, n):
                    return os.read(r, n).decode()

            try:
                with mock.patch.object(tui.sys, "stdin", FakeStdin()):
                    return tui._read_key(timeout=0.5)
            finally:
                os.close(r)

        self.assertEqual(feed(b"\x1b[<0;73;20M"), "click")
        self.assertEqual(tui.last_mouse_position(), (73, 20))
        self.assertEqual(feed(b"\t"), "tab")
        self.assertEqual(feed(b"\x1b"), "esc")
        self.assertEqual(feed(b"\x1b[A"), "up")


class _FakeWinConsole:
    """msvcrt 대역: timeline의 None은 아직 도착하지 않은 간격(kbhit False), 문자열은 한 글자씩 도착."""

    def __init__(self, timeline):
        self.timeline = list(timeline)
        self.index = 0

    def kbhit(self):
        if self.index < len(self.timeline) and self.timeline[self.index] is None:
            self.index += 1
            return False
        return self.index < len(self.timeline)

    def getwch(self):
        ch = self.timeline[self.index]
        self.index += 1
        return ch


class WindowsVtMouseInputTest(unittest.TestCase):
    """Windows msvcrt 분기에서 조각으로 도착하는 SGR 마우스·방향키 시퀀스 파싱."""

    def setUp(self):
        tui._last_mouse.update(x=0, y=0, button=0)

    def _read_key(self, timeline):
        fake = _FakeWinConsole(timeline)
        with mock.patch.object(tui, "msvcrt", fake, create=True), \
                mock.patch.object(tui.os, "name", "nt"):
            return tui._read_key(timeout=0.5)

    def test_chunked_sgr_click_after_esc_gap_is_parsed(self):
        # ESC 뒤 잠깐 간격을 두고 나머지 바이트가 도착해도 기다렸다가 클릭으로 파싱해야 한다
        key = self._read_key(["\x1b", None, None] + list("[<0;76;18M"))
        self.assertEqual(key, "click")
        self.assertEqual(tui.last_mouse_position(), (76, 18))

    def test_chunked_arrow_keys_and_lone_esc(self):
        self.assertEqual(self._read_key(["\x1b", None, "[", None, "A"]), "up")
        self.assertEqual(self._read_key(["\x1b", None, "[", "B"]), "down")
        start = time.monotonic()
        self.assertEqual(self._read_key(["\x1b"]), "esc")
        # ESC 단독은 50ms 대기 뒤 esc로 끝나고 전체 타임아웃(0.5s)까지 붙잡지 않는다
        self.assertLess(time.monotonic() - start, 0.3)

    def test_plain_keys_still_work(self):
        self.assertEqual(self._read_key(["\t"]), "tab")
        self.assertEqual(self._read_key(["\r"]), "enter")
        self.assertEqual(self._read_key(["a"]), "a")


class WindowsVtConsoleModeTest(unittest.TestCase):
    """Windows STDIN 콘솔 모드 설정·복원."""

    def setUp(self):
        self._saved_orig = tui._orig_win_stdin_mode
        tui._orig_win_stdin_mode = None

    def tearDown(self):
        tui._orig_win_stdin_mode = self._saved_orig

    def _kernel32(self, mode_value, get_mode_ok=True, broken=False):
        kernel32 = mock.MagicMock()
        handle = 0x0B  # STD_INPUT_HANDLE 대역
        kernel32.GetStdHandle.return_value = handle

        def get_console_mode(h, ref):
            if broken:
                raise OSError("not a console")
            if not get_mode_ok:
                return 0
            ref._obj.value = mode_value
            return 1

        kernel32.GetConsoleMode.side_effect = get_console_mode
        return kernel32, handle

    def _call(self, kernel32, fn):
        out = io.StringIO()
        windll = mock.MagicMock(kernel32=kernel32)
        with mock.patch("ctypes.windll", windll, create=True), \
                mock.patch.object(tui.os, "name", "nt"), \
                mock.patch.object(tui.os, "system"), \
                mock.patch.object(tui.sys, "stdout", out):
            fn()
        return out.getvalue()

    def test_enable_clears_quick_edit_and_sets_vt_mouse_flags(self):
        orig = 0x01F7  # QUICK_EDIT(0x40) 포함한 기존 모드
        kernel32, handle = self._kernel32(orig)
        out = self._call(kernel32, tui._enable_vt_on_windows)
        kernel32.GetStdHandle.assert_called_once_with(-10)
        kernel32.SetConsoleMode.assert_called_once()
        called_handle, new_mode = kernel32.SetConsoleMode.call_args[0]
        self.assertEqual(called_handle, handle)
        self.assertEqual(new_mode & 0x0040, 0)
        self.assertEqual(new_mode & 0x0080, 0x0080)
        self.assertEqual(new_mode & 0x0010, 0x0010)
        self.assertEqual(new_mode & 0x0200, 0x0200)
        self.assertEqual(new_mode, (orig & ~0x0040) | 0x0080 | 0x0010 | 0x0200)
        self.assertEqual(tui._orig_win_stdin_mode, orig)
        self.assertEqual(out, "\x1b[?1000h\x1b[?1006h")

    def test_restore_returns_to_original_mode(self):
        orig = 0x01F7
        kernel32, handle = self._kernel32(orig)
        out = self._call(kernel32, lambda: (tui._enable_vt_on_windows(), tui._restore_vt_on_windows()))
        self.assertEqual(kernel32.SetConsoleMode.call_args_list[-1][0], (handle, orig))
        self.assertIsNone(tui._orig_win_stdin_mode)
        self.assertTrue(out.endswith("\x1b[?1006l\x1b[?1000l"))

    def test_console_mode_failure_is_ignored(self):
        kernel32, _ = self._kernel32(0, get_mode_ok=False)
        out = self._call(kernel32, tui._enable_vt_on_windows)
        kernel32.SetConsoleMode.assert_not_called()
        self.assertIsNone(tui._orig_win_stdin_mode)
        self.assertEqual(out, "\x1b[?1000h\x1b[?1006h")

    def test_windll_error_does_not_crash(self):
        kernel32, _ = self._kernel32(0, broken=True)
        self._call(kernel32, tui._enable_vt_on_windows)
        self.assertIsNone(tui._orig_win_stdin_mode)
        # 복원할 원래 모드가 없으면 windll을 다시 부르지 않고 끝난다
        self._call(kernel32, tui._restore_vt_on_windows)
        kernel32.SetConsoleMode.assert_not_called()


class NexusMinimizeWebParityTest(unittest.TestCase):
    def test_tui_page_passes_minimized_and_exposes_button(self):
        text = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        self.assertIn("minimized=minimized", text)
        self.assertIn("def nexus_button", text)
        self.assertIn("tui.nexus_chat_layout", text)

    def test_monitor_server_passes_min_and_returns_btn(self):
        text = (ROOT / "monitor-server.py").read_text(encoding="utf-8")
        self.assertIn('query.get("min")', text)
        self.assertIn('payload["btn"]', text)
        self.assertIn("minimized=minimized", text)

    def test_page_html_has_nexus_minimize_click_and_tab(self):
        page = (ROOT / "web" / "page.html").read_text(encoding="utf-8")
        self.assertIn("nexusMin", page)
        self.assertIn("q.set('min', '1')", page)
        self.assertIn("toggleNexusMin", page)
        self.assertIn("nexusHit", page)
        self.assertIn("data.btn", page)
        self.assertIn("e.key === 'Tab' && view === 'nexus'", page)
        # 외부 리소스를 새로 끌어오지 않는다 (기존 xterm CDN 외 <script src>/<link> 없음)
        self.assertEqual(page.count("<script src="), 2)
        self.assertEqual(page.count("<link rel="), 1)

    def test_page_html_has_focus_and_monitor_command_parity(self):
        page = (ROOT / "web" / "page.html").read_text(encoding="utf-8")
        tui_page = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        server = (ROOT / "monitor-server.py").read_text(encoding="utf-8")
        self.assertIn("nexusFocus", page)
        self.assertIn("q.set('focus', '0')", page)
        self.assertIn("setNexusFocus", page)
        self.assertIn("nexusInChat", page)
        self.assertIn("'/monitor'", page)
        self.assertIn("'/mon'", page)
        self.assertIn("'/모니터'", page)
        self.assertIn("setView('main')", page)
        self.assertIn("focused=focused", tui_page)
        self.assertIn('query.get("focus")', server)
        self.assertIn("nexus_chat_command", tui_page)


if __name__ == "__main__":
    unittest.main()
