"""Nexus 채팅창 최소화·복원([_] ↔ [□]) 단위 테스트.

tui.py의 레이아웃·히트박스·렌더·마우스 파싱·상태 전이와
웹 패리티(tui_page.py / page.html) 연결부를 확인한다.
"""
import ctypes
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
        # 버튼 밖 VUI 클릭은 포커스를 해제하고 1줄 바로 자동 접힌다
        self.assertEqual(tui.nexus_apply_input("click", False, True, w, h, 1, 1), (True, False))
        self.assertEqual(tui.nexus_apply_input("click", True, False, w, h, 1, 1), (True, False))

    def test_default_focus_and_blur_visual_difference(self):
        w, h = 78, 24
        focused = tui.render_nexus_frame(width=w, height=h, color=False,
                                         chat_log=["hello"], chat_input="ab", focused=True)
        blurred = tui.render_nexus_frame(width=w, height=h, color=False,
                                         chat_log=["hello"], chat_input="ab", focused=False)
        # 기본값은 포커스 상태 (펼쳐진 채팅창)
        default = tui.render_nexus_frame(width=w, height=h, color=False,
                                         chat_log=["hello"], chat_input="ab")
        self.assertEqual(default, focused)
        fl, bl = plain(focused), plain(blurred)
        self.assertIn("silent> ab_", fl[-2])
        # 포커스가 없으면 1줄 바로 자동 접힘(기존 최소화 상태와 같은 모양)
        self.assertEqual(len(fl), len(bl))
        self.assertNotIn("▌", "\n".join(bl))
        self.assertFalse(any("silent>" in ln for ln in bl))
        self.assertIn("[□]", bl[-1])
        self.assertTrue(bl[-1].startswith("┌") and bl[-1].endswith("┐"))
        minimized = plain(tui.render_nexus_frame(width=w, height=h, color=False,
                                                 chat_log=["hello"], chat_input="ab", minimized=True))
        self.assertEqual(len(bl), len(minimized))
        self.assertEqual(bl[-1], minimized[-1])
        self.assertFalse(any("silent>" in ln for ln in minimized))

    def test_collapsed_bar_expands_on_tab_enter_slash_and_click(self):
        w, h = 80, 24
        # Tab으로 포커스 복귀 → 펼침
        self.assertEqual(tui.nexus_apply_input("tab", True, False, w, h), (False, True))
        # Enter로 포커스 복귀 → 펼침
        r = tui.nexus_handle_key("enter", "", True, False, w, h)
        self.assertEqual((r["minimized"], r["focused"]), (False, True))
        # /로 포커스 복귀 → 펼침 + 명령 입력 시작
        r = tui.nexus_handle_key("/", "", True, False, w, h)
        self.assertEqual((r["minimized"], r["focused"]), (False, True))
        self.assertEqual(r["chat_input"], "/")
        # 1줄 바 클릭으로 펼침 + 포커스
        lay_m = tui.nexus_chat_layout(w, h, minimized=True)
        r = tui.nexus_handle_key("click", "", True, False, w, h, 5, lay_m["button_row"] + 1)
        self.assertEqual((r["minimized"], r["focused"]), (False, True))

    def test_click_inside_chat_refocuses_and_outside_blurs(self):
        w, h = 80, 24
        lay = tui.nexus_chat_layout(w, h, minimized=False)
        chat_col = 5
        inside_y = lay["chat_h"] + lay["vui_h"] - 1  # 1-based 마지막 줄
        outside_y = 3
        self.assertEqual(tui.nexus_click_target(chat_col, inside_y, w, h), "chat")
        self.assertEqual(tui.nexus_click_target(chat_col, lay["button_row"] + 1, w, h), "chat")
        self.assertEqual(tui.nexus_click_target(chat_col, outside_y, w, h), "outside")
        # 포커스 중 바깥 클릭 → 블러 + 1줄 바 자동 접힘
        m, f = tui.nexus_apply_input("click", False, True, w, h, chat_col, outside_y)
        self.assertEqual((m, f), (True, False))
        # 접힌 1줄 바 안쪽 클릭 → 펼침 + 포커스
        lay_m = tui.nexus_chat_layout(w, h, minimized=True)
        m, f = tui.nexus_apply_input("click", m, f, w, h, chat_col, lay_m["button_row"] + 1)
        self.assertEqual((m, f), (False, True))
        # 펼쳐진 채팅 안쪽 클릭은 포커스 유지
        lay_f = tui.nexus_chat_layout(w, h, minimized=False)
        m, f = tui.nexus_apply_input("click", False, True, w, h, chat_col, lay_f["button_row"] + 1)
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
            self.assertNotIn("send", r)
        # 알 수 없는 /명령은 일반 메시지처럼 agent-bridge로 보낸다
        r = tui.nexus_handle_key("enter", "/unknown", False, True, w, h)
        self.assertIsNone(r["command"])
        self.assertEqual(r["chat_input"], "")
        self.assertEqual(r["append"], ["silent> /unknown"])
        self.assertEqual(r["send"], "/unknown")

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


# Windows 콘솔 INPUT_RECORD 대역
def _win_key_record(vk, char="\x00", key_down=True):
    record = tui._WinInputRecord()
    record.EventType = tui.WIN_KEY_EVENT
    record.Event.KeyEvent.bKeyDown = key_down
    record.Event.KeyEvent.wRepeatCount = 1
    record.Event.KeyEvent.wVirtualKeyCode = vk
    record.Event.KeyEvent.uChar = char
    return record


def _win_mouse_record(x, y, button_state=0, event_flags=0):
    record = tui._WinInputRecord()
    record.EventType = tui.WIN_MOUSE_EVENT
    record.Event.MouseEvent.dwMousePosition.X = x
    record.Event.MouseEvent.dwMousePosition.Y = y
    record.Event.MouseEvent.dwButtonState = button_state
    record.Event.MouseEvent.dwEventFlags = event_flags
    return record


def _win_other_record(event_type):
    record = tui._WinInputRecord()
    record.EventType = event_type
    return record


class _FakeNativeKernel32:
    """kernel32 대역: events 큐의 INPUT_RECORD를 Peek/ReadConsoleInputW로 돌려준다."""

    def __init__(self, events=(), mode=0x01F7, get_mode_ok=True, get_mode_error=False):
        self.events = list(events)
        self.mode = mode
        self.get_mode_ok = get_mode_ok
        self.get_mode_error = get_mode_error
        self.handle = 0x0B  # STD_INPUT_HANDLE 대역
        self.GetStdHandle = mock.MagicMock(side_effect=self._get_std_handle)
        self.GetConsoleMode = mock.MagicMock(side_effect=self._get_console_mode)
        self.SetConsoleMode = mock.MagicMock(side_effect=self._set_console_mode)
        self.PeekConsoleInputW = mock.MagicMock(side_effect=self._peek_console_input)
        self.ReadConsoleInputW = mock.MagicMock(side_effect=self._read_console_input)

    def _get_std_handle(self, nstd):
        return self.handle

    def _get_console_mode(self, handle, mode_ref):
        if self.get_mode_error:
            raise OSError("not a console")
        if not self.get_mode_ok:
            return 0
        mode_ref._obj.value = self.mode
        return 1

    def _set_console_mode(self, handle, new_mode):
        self.mode = new_mode
        return 1

    @staticmethod
    def _write_record(buf, record):
        target = buf._obj
        ctypes.memmove(ctypes.addressof(target), ctypes.addressof(record), ctypes.sizeof(record))

    def _peek_console_input(self, handle, buf, length, count_ref):
        count_ref._obj.value = 1 if self.events else 0
        if self.events:
            self._write_record(buf, self.events[0])
        return 1

    def _read_console_input(self, handle, buf, length, count_ref):
        if not self.events:
            count_ref._obj.value = 0
            return 0
        self._write_record(buf, self.events.pop(0))
        count_ref._obj.value = 1
        return 1


class WindowsNativeConsoleInputTest(unittest.TestCase):
    """Windows 콘솔 STDIN을 ReadConsoleInputW로 읽어 프레임 루프가 멈추지 않는지 확인한다."""

    def setUp(self):
        self._saved_orig = tui._orig_win_stdin_mode
        self._saved_native = tui._win_native_input
        tui._orig_win_stdin_mode = None
        tui._win_native_input = None
        tui._last_mouse.update(x=0, y=0, button=0)

    def tearDown(self):
        tui._orig_win_stdin_mode = self._saved_orig
        tui._win_native_input = self._saved_native

    def _read_key(self, kernel32, timeout=0.05):
        tui._win_native_input = None  # 테스트마다 새 fake kernel32를 쓰도록 캐시를 비운다
        windll = mock.MagicMock(kernel32=kernel32)
        with mock.patch("ctypes.windll", windll, create=True), \
                mock.patch.object(tui.os, "name", "nt"):
            return tui._read_key(timeout=timeout)

    def test_no_events_returns_empty_after_timeout_without_blocking(self):
        kernel32 = _FakeNativeKernel32()
        start = time.monotonic()
        key = self._read_key(kernel32, timeout=0.05)
        elapsed = time.monotonic() - start
        self.assertEqual(key, "")
        self.assertGreaterEqual(elapsed, 0.04)
        self.assertLess(elapsed, 0.3)
        self.assertGreater(kernel32.PeekConsoleInputW.call_count, 1)
        self.assertEqual(kernel32.PeekConsoleInputW.call_args[0][0], kernel32.handle)

    def test_mouse_move_focus_and_key_up_are_ignored_without_blocking(self):
        kernel32 = _FakeNativeKernel32([
            _win_mouse_record(3, 4, button_state=0, event_flags=0x0001),  # MOUSE_MOVED
            _win_other_record(0x0010),  # FOCUS_EVENT
            _win_other_record(0x0008),  # MENU_EVENT
            _win_other_record(0x0004),  # WINDOW_BUFFER_SIZE_EVENT
            _win_key_record(0x4D, "m", key_down=False),  # 키 뗌
            _win_mouse_record(5, 6, button_state=0x0002),  # 우클릭
            _win_mouse_record(5, 6, button_state=0x0001, event_flags=0x0004),  # 휠
            _win_mouse_record(5, 6, button_state=0x0000),  # 왼쪽 버튼 릴리즈
        ])
        start = time.monotonic()
        key = self._read_key(kernel32, timeout=0.05)
        elapsed = time.monotonic() - start
        self.assertEqual(key, "")
        self.assertLess(elapsed, 0.3)
        self.assertEqual(kernel32.events, [])  # 무시할 이벤트도 모두 소비한다
        self.assertEqual(tui.last_mouse_position(), (0, 0))

    def test_ignored_event_before_key_still_returns_key(self):
        kernel32 = _FakeNativeKernel32([
            _win_mouse_record(3, 4, button_state=0, event_flags=0x0001),
            _win_key_record(0x4D, "m"),
        ])
        self.assertEqual(self._read_key(kernel32, timeout=0.5), "m")

    def test_left_click_press_returns_click_with_one_based_position(self):
        kernel32 = _FakeNativeKernel32([
            _win_mouse_record(10, 10, button_state=0, event_flags=0x0001),  # 이동
            _win_mouse_record(75, 17, button_state=0x0001, event_flags=0),  # 왼쪽 클릭 press
            _win_mouse_record(75, 17, button_state=0x0000, event_flags=0),  # 릴리즈
        ])
        self.assertEqual(self._read_key(kernel32, timeout=0.5), "click")
        self.assertEqual(tui.last_mouse_position(), (76, 18))
        # 뒤따른 릴리즈는 클릭으로 치지 않고 버퍼에서 소비한다
        self.assertEqual(self._read_key(kernel32, timeout=0.02), "")
        self.assertEqual(kernel32.events, [])
        self.assertEqual(tui.last_mouse_position(), (76, 18))

    def test_key_events_map_to_keys_and_characters(self):
        cases = [
            (0x09, "\t", "tab"),
            (0x0D, "\r", "enter"),
            (0x08, "\x08", "backspace"),
            (0x1B, "\x1b", "esc"),
            (0x26, "\x00", "up"),
            (0x28, "\x00", "down"),
            (0x4D, "m", "m"),
            (0xBF, "/", "/"),
            (0x00, "가", "가"),
            (0x43, "\x03", "\x03"),  # Ctrl+C
        ]
        for vk, char, expected in cases:
            with self.subTest(vk=hex(vk), char=char):
                kernel32 = _FakeNativeKernel32([_win_key_record(vk, char)])
                self.assertEqual(self._read_key(kernel32, timeout=0.5), expected)

    def test_key_without_mapping_or_char_is_ignored(self):
        kernel32 = _FakeNativeKernel32([
            _win_key_record(0x10, "\x00", key_down=True),  # Shift: 키 코드도 문자도 없다
            _win_key_record(0x4D, "m", key_down=True),
        ])
        self.assertEqual(self._read_key(kernel32, timeout=0.5), "m")


class WindowsConsoleModeTest(unittest.TestCase):
    """Windows STDIN 콘솔 모드 설정·복원."""

    def setUp(self):
        self._saved_orig = tui._orig_win_stdin_mode
        self._saved_native = tui._win_native_input
        tui._orig_win_stdin_mode = None
        tui._win_native_input = None

    def tearDown(self):
        tui._orig_win_stdin_mode = self._saved_orig
        tui._win_native_input = self._saved_native

    def _call(self, kernel32, fn):
        out = io.StringIO()
        windll = mock.MagicMock(kernel32=kernel32)
        with mock.patch("ctypes.windll", windll, create=True), \
                mock.patch.object(tui.os, "name", "nt"), \
                mock.patch.object(tui.os, "system"), \
                mock.patch.object(tui.sys, "stdout", out):
            fn()
        return out.getvalue()

    def test_enable_clears_quick_edit_and_vt_input_and_sets_native_mouse_flags(self):
        orig = 0x03F7  # QUICK_EDIT(0x40)·VT INPUT(0x200) 포함한 기존 모드
        kernel32 = _FakeNativeKernel32(mode=orig)
        out = self._call(kernel32, tui._enable_vt_on_windows)
        kernel32.GetStdHandle.assert_called_once_with(-10)
        kernel32.SetConsoleMode.assert_called_once()
        called_handle, new_mode = kernel32.SetConsoleMode.call_args[0]
        self.assertEqual(called_handle, kernel32.handle)
        self.assertEqual(new_mode & 0x0040, 0)  # QUICK_EDIT 해제
        self.assertEqual(new_mode & 0x0200, 0)  # ENABLE_VIRTUAL_TERMINAL_INPUT 켜지 않음
        self.assertEqual(new_mode & 0x0080, 0x0080)
        self.assertEqual(new_mode & 0x0010, 0x0010)
        self.assertEqual(new_mode, (orig & ~0x0040 & ~0x0200) | 0x0080 | 0x0010)
        self.assertEqual(tui._orig_win_stdin_mode, orig)
        # Windows에서는 VT 마우스 추적 시퀀스(\x1b[?1000h\x1b[?1006h)를 쓰지 않는다
        self.assertEqual(out, "")
        self.assertEqual(tui._win_native_input, (kernel32, kernel32.handle))

    def test_restore_returns_to_original_mode_without_mouse_tracking_escape(self):
        orig = 0x01E7  # QUICK_EDIT·VT INPUT 없는 기존 모드
        kernel32 = _FakeNativeKernel32(mode=orig)
        out = self._call(kernel32, lambda: (tui._enable_vt_on_windows(), tui._restore_vt_on_windows()))
        self.assertEqual(kernel32.SetConsoleMode.call_args_list[-1][0], (kernel32.handle, orig))
        self.assertIsNone(tui._orig_win_stdin_mode)
        self.assertIsNone(tui._win_native_input)
        self.assertEqual(out, "")

    def test_console_mode_failure_is_ignored_and_read_falls_back_to_msvcrt(self):
        kernel32 = _FakeNativeKernel32(get_mode_ok=False)
        out = self._call(kernel32, tui._enable_vt_on_windows)
        kernel32.SetConsoleMode.assert_not_called()
        self.assertIsNone(tui._orig_win_stdin_mode)
        self.assertFalse(tui._win_native_input)
        self.assertEqual(out, "")
        # 콘솔이 아닌 stdin은 기존 msvcrt 경로로 읽는다
        fake = _FakeWinConsole(["\t", "\r"])
        with mock.patch.object(tui, "msvcrt", fake, create=True), \
                mock.patch.object(tui.os, "name", "nt"):
            self.assertEqual(tui._read_key(timeout=0.5), "tab")
            self.assertEqual(tui._read_key(timeout=0.5), "enter")

    def test_windll_error_does_not_crash(self):
        kernel32 = _FakeNativeKernel32(get_mode_error=True)
        self._call(kernel32, tui._enable_vt_on_windows)
        self.assertIsNone(tui._orig_win_stdin_mode)
        self.assertFalse(tui._win_native_input)
        # 복원할 원래 모드가 없으면 windll을 다시 부르지 않고 끝난다
        self._call(kernel32, tui._restore_vt_on_windows)
        kernel32.SetConsoleMode.assert_not_called()


class WindowsMsvcrtFallbackInputTest(unittest.TestCase):
    """리다이렉션·비콘솔 stdin에서 msvcrt 폴백이 조각난 SGR 시퀀스를 파싱하는지 확인한다."""

    def setUp(self):
        self._saved_native = tui._win_native_input
        tui._win_native_input = None
        tui._last_mouse.update(x=0, y=0, button=0)

    def tearDown(self):
        tui._win_native_input = self._saved_native

    def _read_key(self, timeline):
        tui._win_native_input = None  # 테스트마다 콘솔 판정을 새로 하도록 캐시를 비운다
        fake = _FakeWinConsole(timeline)
        kernel32 = _FakeNativeKernel32(get_mode_ok=False)
        windll = mock.MagicMock(kernel32=kernel32)
        with mock.patch("ctypes.windll", windll, create=True), \
                mock.patch.object(tui, "msvcrt", fake, create=True), \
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
        # 포커스 ↔ 접힘/펼침 연동: effNexusMin()이 프레임 min과 클릭/키 전환에 쓰인다
        self.assertIn("function effNexusMin", page)
        self.assertIn("effNexusMin()", page)
        self.assertIn("nexusFocus = !!on;", page)
        self.assertIn("nexusMin = !on;", page)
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
