"""M11 PR 1 테스트: 단일 창 다중 열 그리드·드라이브 버튼·키 입력 디코더(Alt/F10~F12/Ctrl+I·Z).

- 그리드 순수 함수(열 수 하이브리드 계산, 셀 배치, 열 우선 위치/이동, 스크롤바)
- 목록 끝 드라이브 버튼([-A-] …) 항목과 선택·빠른찾기 제외, [ / ] 선택막대 이동
- render_m11_frame 단일 창 그리드 렌더(좌/우 패널 없음, 드라이브 행, 스크롤바)
- 키 디코더: Windows 수정키 비트(alt+문자·ctrl+i/z·shift+화살표·F1/F4/F9~F12),
  POSIX ESC 시퀀스(f10~f12·shift+화살표·alt+문자), Ctrl+Z, Tab
- normalize_m11_key 토큰→동작 표
- tui.py 연결(좌/우 그리드 우선, Shift+화살표 전환 별칭, M11 한정 ISIG)
"""
import inspect
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import tui  # noqa: E402
import tui_m11  # noqa: E402


def _entries(count=4):
    rows = [{"name": "..", "is_up": True, "is_dir": True, "rel": ""}]
    for i in range(count):
        rows.append({
            "name": "file%02d.txt" % i, "ext": "TXT", "size_text": str(100 + i),
            "time": "27-01-01 00:00", "is_dir": False, "is_up": False,
            "rel": "file%02d.txt" % i, "color": "#AAAAAA",
        })
    return rows


def _listing(count=1):
    entries = _entries(count)
    return {
        "display_path": "Path /repo/", "volume": "Volume [ROOT]", "sort": "name",
        "counts": {"files": count, "dirs": 0, "bytes_text": "500", "free_text": "1G"},
        "entries": entries,
    }


def _plain(frame):
    return tui.ANSI_RE.sub("", frame)


def _win_record(vk, ch="\x00", state=0, key_down=True):
    record = tui._WinInputRecord()
    record.EventType = tui.WIN_KEY_EVENT
    record.Event.KeyEvent.bKeyDown = key_down
    record.Event.KeyEvent.wRepeatCount = 1
    record.Event.KeyEvent.wVirtualKeyCode = vk
    record.Event.KeyEvent.uChar = ch
    record.Event.KeyEvent.dwControlKeyState = state
    return record


class M11GridColumnsTest(unittest.TestCase):
    def test_width_and_height_hybrid_column_count(self):
        # 40·60칸은 1열만, 78칸은 최대 2열(파일 수가 적으면 1열)
        self.assertEqual(tui_m11.m11_grid_columns(100, 40, 12), 1)
        self.assertEqual(tui_m11.m11_grid_columns(100, 60, 16), 1)
        self.assertEqual(tui_m11.m11_grid_columns(5, 78, 16), 1)
        self.assertEqual(tui_m11.m11_grid_columns(20, 78, 16), 2)
        self.assertEqual(tui_m11.m11_grid_columns(200, 78, 16), 2)
        # 120×20(rows=15): 폭 허용 최대 5열, 파일 수에 맞는 열 수와 교차한다
        self.assertEqual(tui_m11.m11_grid_columns(10, 120, 20), 1)
        self.assertEqual(tui_m11.m11_grid_columns(20, 120, 20), 2)
        self.assertEqual(tui_m11.m11_grid_columns(50, 120, 20), 4)
        self.assertEqual(tui_m11.m11_grid_columns(100, 120, 20), 5)
        # 넓은 화면에서는 최대 6열
        self.assertEqual(tui_m11.m11_grid_columns(300, 140, 20), 6)

    def test_maximized_tall_window_keeps_and_expands_columns_by_width(self):
        # 창을 최대화해 세로가 길어져도 1열로 줄지 않고 가로 폭에 맞춰 열이 늘어난다.
        # 78칸·높이 50: 예전에는 rows=45라 needed=1이 되어 1열로 떨어졌다.
        self.assertEqual(tui_m11.m11_grid_columns(40, 78, 50), 2)
        self.assertEqual(tui_m11.m11_grid_columns(21, 78, 50), 2)
        # 같은 항목 수라도 가로가 넓은 최대화 창에서는 더 많은 열(최대 6열)을 쓴다.
        self.assertEqual(tui_m11.m11_grid_columns(40, 200, 50), 3)
        self.assertEqual(tui_m11.m11_grid_columns(100, 200, 50), 6)
        self.assertGreaterEqual(tui_m11.m11_grid_columns(40, 200, 50),
                                tui_m11.m11_grid_columns(40, 78, 20))
        # 한 열은 상한 15행을 넘지 않게 항목을 균등 배치한다.
        self.assertEqual(tui_m11.m11_grid_rows(40, 78, 50), 15)
        self.assertEqual(tui_m11.m11_grid_rows(21, 78, 50), 11)
        # 실제 렌더: 최대화 크기(78×50)에서 21개 항목이 2열로 나뉘어 같은 줄에 보인다.
        listing = _listing(20)
        frame = tui.render_m11_frame(listing, width=78, height=50, color=False, cursor=0)
        lines = _plain(frame).split("\n")
        row0 = next(ln for ln in lines if ".." in ln and "file10.tx" in ln)
        self.assertIn("file00.tx", lines[lines.index(row0) + 1])

    def test_column_count_is_always_between_one_and_six(self):
        for width in (20, 40, 60, 78, 100, 120, 160, 240):
            for height in (10, 16, 24, 40):
                for count in (0, 1, 7, 40, 400):
                    with self.subTest(width=width, height=height, count=count):
                        cols = tui_m11.m11_grid_columns(count, width, height)
                        self.assertGreaterEqual(cols, 1)
                        self.assertLessEqual(cols, 6)

    def test_cell_layout_omits_size_column_in_five_and_six_columns(self):
        for cols in (1, 2, 3, 4):
            layout = tui_m11.m11_cell_layout(cols, 38)
            self.assertEqual(layout["size_w"], 8, cols)
            self.assertGreaterEqual(layout["name_w"], 6)
        for cols in (5, 6):
            layout = tui_m11.m11_cell_layout(cols, 24)
            self.assertEqual(layout["size_w"], 0, cols)
            self.assertGreaterEqual(layout["name_w"], 4)

    def test_cell_layout_field_widths_sum_to_cell_width(self):
        for cell_w in (38, 30, 24, 21, 18, 12):
            for cols in (1, 2, 5, 6):
                layout = tui_m11.m11_cell_layout(cols, cell_w)
                total = layout["marker_w"] + layout["name_w"]
                for field in ("ext_w", "size_w", "time_w"):
                    if layout[field]:
                        total += 1 + layout[field]
                self.assertEqual(total, cell_w, (cols, cell_w, layout))

    def test_grid_pos_and_index_are_column_first(self):
        self.assertEqual(tui_m11.m11_grid_pos(0, 4, 3), (0, 0))
        self.assertEqual(tui_m11.m11_grid_pos(5, 4, 3), (1, 1))
        self.assertEqual(tui_m11.m11_grid_pos(8, 4, 3), (0, 2))
        self.assertEqual(tui_m11.m11_grid_index(1, 1, 4), 5)
        self.assertEqual(tui_m11.m11_grid_index(0, 2, 4), 8)
        # 범위를 벗어나면 잘라 쓴다
        self.assertEqual(tui_m11.m11_grid_index(99, 0, 4), 3)
        self.assertEqual(tui_m11.m11_grid_index(0, 9, 4, cols=3), 8)
        self.assertEqual(tui_m11.m11_grid_index(0, 9, 4, cols=3, count=5), 4)

    def test_grid_move_left_right_moves_one_column_and_up_down_one_row(self):
        # 120×20, 90항목 → cols 5, rows 15
        cols = tui_m11.m11_grid_columns(90, 120, 20)
        self.assertEqual(cols, 5)
        count = 90
        self.assertEqual(tui_m11.m11_grid_move(0, "right", count, 120, 20), 15)
        self.assertEqual(tui_m11.m11_grid_move(15, "left", count, 120, 20), 0)
        self.assertEqual(tui_m11.m11_grid_move(3, "down", count, 120, 20), 4)
        self.assertEqual(tui_m11.m11_grid_move(0, "up", count, 120, 20), 0)
        self.assertEqual(tui_m11.m11_grid_move(count - 1, "right", count, 120, 20), count - 1)
        self.assertEqual(tui_m11.m11_grid_move(16, "left", count, 120, 20), 1)
        self.assertEqual(tui_m11.m11_grid_move(5, "home", count, 120, 20), 0)
        self.assertEqual(tui_m11.m11_grid_move(5, "end", count, 120, 20), count - 1)
        self.assertEqual(tui_m11.m11_grid_move(0, "pagedown", count, 120, 20), 75)
        self.assertEqual(tui_m11.m11_grid_move(80, "pageup", count, 120, 20), 5)
        self.assertEqual(tui_m11.m11_grid_move(0, "x", count, 120, 20), 0)
        self.assertEqual(tui_m11.m11_grid_move(0, "right", 0, 120, 20), 0)

    def test_scroll_thumb_spans_pages(self):
        self.assertEqual(tui_m11.m11_scroll_thumb(15, 10, 15, 0), (0, 0))
        start0, size = tui_m11.m11_scroll_thumb(15, 90, 75, 0)
        self.assertEqual(start0, 0)
        self.assertGreaterEqual(size, 1)
        self.assertLessEqual(size, 15)
        start1, size1 = tui_m11.m11_scroll_thumb(15, 90, 75, 1)
        self.assertEqual(size1, size)
        self.assertEqual(start1 + size1, 15)


class M11DriveButtonsTest(unittest.TestCase):
    def test_display_items_appends_windows_drive_buttons(self):
        entries = [{"name": "a.txt", "rel": "a.txt", "is_dir": False}]
        items = tui_m11.m11_display_items(entries, ["C:\\", "D:\\"], "D:\\")
        self.assertEqual(len(items), 3)
        self.assertFalse(items[0].get("is_drive"))
        win = items[1]
        self.assertTrue(win["is_drive"])
        self.assertTrue(win["is_dir"])
        self.assertEqual(win["name"], "[-C-]")
        self.assertEqual(win["label"], "C:")
        self.assertEqual(win["display_name"], "[-C-] C:")
        self.assertEqual(win["root_path"], "C:\\")
        self.assertFalse(win["current"])
        self.assertTrue(items[2]["current"])
        self.assertEqual(items[2]["name"], "[-D-]")

    def test_display_items_letters_and_labels_for_posix_roots(self):
        items = tui_m11.m11_display_items([], ["/", "/tmp/repo"], "/tmp/repo")
        self.assertEqual([it["name"] for it in items], ["[-A-]", "[-B-]"])
        self.assertEqual([it["label"] for it in items], ["/", "repo"])
        self.assertEqual(items[1]["display_name"], "[-B-] repo")
        self.assertTrue(items[1]["current"])
        self.assertFalse(items[0]["current"])
        self.assertEqual(tui_m11.m11_drive_letter("c:/", 0), "C")
        self.assertEqual(tui_m11.m11_drive_letter("/opt", 26), "A")

    def test_drive_items_are_excluded_from_selection_and_operations(self):
        entries = _entries(2)
        items = tui_m11.m11_display_items(entries, ["/", "/repo"], "/")
        drive_idx = len(entries)
        self.assertTrue(items[drive_idx]["is_drive"])
        # 커서가 드라이브에 있어도 파일 작업 대상은 없다
        self.assertEqual(tui_m11.m11_op_targets(items, drive_idx, set()), [])
        # 전체 선택·반전·빠른 찾기는 드라이브 항목을 넣지 않는다
        picked = tui_m11.m11_select_all(items, set())
        self.assertEqual(picked, {"file00.txt", "file01.txt"})
        self.assertNotIn("[-A-]", picked)
        inverted = tui_m11.m11_invert_selection(items, set())
        self.assertEqual(inverted, {"file00.txt", "file01.txt"})
        self.assertEqual(tui_m11.m11_quick_indices(items, "[-"), [])
        self.assertEqual(tui_m11.m11_quick_indices(items, "A"), [])

    def test_drive_step_moves_bar_between_drive_buttons(self):
        entries = _entries(2)
        items = tui_m11.m11_display_items(entries, ["/", "/repo", "/opt"], "/")
        first = len(entries)
        self.assertEqual(tui_m11.m11_drive_step(items, 0, 1), first)
        self.assertEqual(tui_m11.m11_drive_step(items, first, 1), first + 1)
        self.assertEqual(tui_m11.m11_drive_step(items, first + 2, 1), first)
        self.assertEqual(tui_m11.m11_drive_step(items, first, -1), first + 2)
        self.assertEqual(tui_m11.m11_drive_step(items, first + 1, -1), first)
        # 커서가 파일 목록에 있을 때 ]는 첫 드라이브, [는 마지막 드라이브로 간다
        self.assertEqual(tui_m11.m11_drive_step(items, 1, 1), first)
        self.assertEqual(tui_m11.m11_drive_step(items, 1, -1), first + 2)
        # 드라이브가 없으면 커서를 그대로 둔다
        self.assertEqual(tui_m11.m11_drive_step(entries, 1, 1), 1)


class M11NormalizeKeyTest(unittest.TestCase):
    def test_original_mdir_iii_tokens_map_to_actions(self):
        expected = {
            "alt+c": "copy", "alt+m": "move", "alt+r": "rename", "alt+k": "mkdir",
            "alt+d": "delete", "alt+v": "view", "alt+x": "quit",
            "f1": "help", "f10": "mcd", "f11": "qcd", "f12": "menu",
            "ctrl+i": "find", "alt+i": "find",
            "ctrl+z": "attrs", "/": "command_line",
        }
        for token, action in expected.items():
            with self.subTest(token=token):
                self.assertEqual(tui_m11.normalize_m11_key(token), action)
        self.assertEqual(tui_m11.normalize_m11_key("ALT+C"), "copy")
        # Tab/Shift+Tab은 상위 탭 전환이라 M11 찾기로 보지 않는다
        self.assertIsNone(tui_m11.normalize_m11_key("tab"))
        self.assertIsNone(tui_m11.normalize_m11_key("shift+tab"))
        for unknown in ("", None, "x", "f5", "shift+left", "ctrl+l"):
            with self.subTest(unknown=unknown):
                self.assertIsNone(tui_m11.normalize_m11_key(unknown))

    def test_help_lines_cover_every_menu_item_within_width(self):
        lines = tui_m11.m11_help_lines(80)
        joined = " ".join(lines)
        for key, label in tui_m11.M11_MENU_ITEMS:
            self.assertIn("[%s] %s" % (key, label), joined)
        for line in lines:
            self.assertLessEqual(tui._disp_width(line), 80)
        self.assertIn(("e", "에이전트"), tui_m11.M11_MENU_ITEMS)
        self.assertEqual(tui_m11.M11_FOOTER_ITEMS[0], ("F1", "도움말"))
        self.assertIn(("F10", "MCD"), tui_m11.M11_FOOTER_ITEMS)


class M11GridRenderTest(unittest.TestCase):
    def test_single_window_grid_fits_sizes_and_has_no_panel_titles(self):
        listing = _listing(6)
        for width, height in ((40, 12), (60, 16), (78, 16), (120, 24), (160, 30)):
            with self.subTest(width=width, height=height):
                frame = tui.render_m11_frame(listing, width=width, height=height, color=False,
                                             roots=["/", "/repo"], current_root="/")
                lines = frame.split("\n")
                self.assertEqual(len(lines), height)
                for line in lines:
                    self.assertLessEqual(tui._disp_width(line), width)
                plain = _plain(frame)
                self.assertNotIn("Left", plain)
                self.assertNotIn("Right", plain)
                self.assertIn("M11 · WRITE", plain)
                self.assertIn("M11 · Mdir III", plain)
                self.assertIn("[F1] 도움말", plain)
                self.assertIn("[F10] MCD", plain)
                if width >= 78:
                    self.assertIn("[F11] QCD", plain)
                    self.assertIn("[F12] 메뉴", plain)
                    self.assertIn("[Alt+X] 나가기", plain)
                self.assertIn("file00", plain)
                # 드라이브 버튼은 목록 끝(필요하면 다음 페이지)에 붙는다
                drive_frame = tui.render_m11_frame(listing, width=width, height=height,
                                                   color=False, cursor=99, roots=["/", "/repo"],
                                                   current_root="/")
                drive_plain = _plain(drive_frame)
                self.assertEqual(len(drive_frame.split("\n")), height)
                for line in drive_frame.split("\n"):
                    self.assertLessEqual(tui._disp_width(line), width)
                self.assertIn("[-A-]", drive_plain)

    def test_drive_buttons_follow_entries_and_cursor_shows_switch_hint(self):
        listing = _listing(2)
        roots = ["/", "/repo", "/opt"]
        frame = tui.render_m11_frame(listing, width=120, height=20, color=False,
                                     cursor=0, roots=roots, current_root="/repo")
        plain = _plain(frame)
        self.assertLess(plain.index("file01.txt"), plain.index("[-A-]"))
        self.assertIn("[-A-] /", plain)
        self.assertIn("[-B-] repo", plain)
        self.assertIn("[-C-] opt", plain)
        # 드라이브 행에 커서를 두면 상태줄에 전환 안내와 현재 표시가 나온다
        first_drive = len(listing["entries"])
        frame = tui.render_m11_frame(listing, width=120, height=20, color=False,
                                     cursor=first_drive, roots=roots, current_root="/repo")
        plain = _plain(frame)
        self.assertIn("Drive [-A-] / (Enter 전환)", plain)
        self.assertIn("▸[-A-]", plain)
        frame = tui.render_m11_frame(listing, width=120, height=20, color=False,
                                     cursor=first_drive + 1, roots=roots, current_root="/repo")
        plain = _plain(frame)
        self.assertIn("Drive [-B-] repo [현재] (Enter 전환)", plain)
        # 확장자색은 단일 창에서도 파일명에 유지된다(커서가 아닌 행)
        color_frame = tui.render_m11_frame(listing, width=120, height=20, color=True,
                                           cursor=0, roots=roots, current_root="/repo",
                                           theme="crt-green")
        self.assertIn("38;2;170;170;170", color_frame)

    def test_many_entries_scroll_and_page_cursor(self):
        listing = _listing(30)
        # 100×12: rows 7, 2열 → 한 화면 14개, 31개(..포함)는 두 페이지 이상
        frame = tui.render_m11_frame(listing, width=100, height=12, color=False, cursor=0)
        plain = _plain(frame)
        self.assertIn("█", plain)
        self.assertIn("file00.txt", plain)
        self.assertIn("file06.txt", plain)  # 둘째 열 첫 행(열 우선: 0=.., 7=file06)
        self.assertNotIn("file14.txt", plain)
        frame = tui.render_m11_frame(listing, width=100, height=12, color=False, cursor=14)
        plain = _plain(frame)
        self.assertIn("file14.txt", plain)
        self.assertNotIn("file00.txt", plain)

    def test_footer_shows_full_command_help_when_f1_help_open(self):
        listing = _listing(2)
        frame = tui.render_m11_frame(listing, width=100, height=20, color=False,
                                     help_lines=tui_m11.m11_help_lines(90), help_offset=0)
        plain = _plain(frame)
        self.assertIn("Help · M11 키 안내", plain)
        self.assertIn("[e] 에이전트", plain)
        self.assertIn("Esc/F1", plain)
        self.assertEqual(len(frame.split("\n")), 20)


class M11KeyDecoderTest(unittest.TestCase):
    def test_windows_alt_letter_and_ctrl_tokens_and_function_keys(self):
        self.assertEqual(tui._win_record_key(_win_record(0x43, "c", 0x0002)), "alt+c")
        self.assertEqual(tui._win_record_key(_win_record(0x58, "x", 0x0001)), "alt+x")
        self.assertEqual(tui._win_record_key(_win_record(0x56, "\x00", 0x0002)), "alt+v")
        self.assertEqual(tui._win_record_key(_win_record(0x4D, "M", 0x0002)), "alt+m")
        self.assertEqual(tui._win_record_key(_win_record(0x49, "\t", 0x0008)), "ctrl+i")
        self.assertEqual(tui._win_record_key(_win_record(0x5A, "\x1a", 0x0004)), "ctrl+z")
        self.assertEqual(tui._win_record_key(_win_record(0x25, "\x00", 0x0010)), "shift+left")
        self.assertEqual(tui._win_record_key(_win_record(0x27, "\x00", 0x0010)), "shift+right")
        self.assertEqual(tui._win_record_key(_win_record(0x09, "\t", 0x0010)), "shift+tab")
        self.assertEqual(tui._win_record_key(_win_record(0x09, "\t", 0x0000)), "tab")
        self.assertEqual(tui._win_record_key(_win_record(0x70)), "f1")
        self.assertEqual(tui._win_record_key(_win_record(0x73)), "f4")
        self.assertEqual(tui._win_record_key(_win_record(0x78)), "f9")
        self.assertEqual(tui._win_record_key(_win_record(0x79)), "f10")
        self.assertEqual(tui._win_record_key(_win_record(0x7A)), "f11")
        self.assertEqual(tui._win_record_key(_win_record(0x7B)), "f12")
        self.assertEqual(tui._win_record_key(_win_record(0x7A, "\x00", 0x0002)), "alt+f11")
        # 수정키가 없는 기존 키·Ctrl+C(0x03) 경로는 그대로다
        self.assertEqual(tui._win_record_key(_win_record(0x25)), "left")
        self.assertEqual(tui._win_record_key(_win_record(0x43, "\x03")), "\x03")
        self.assertEqual(tui._win_record_key(_win_record(0x43, "c")), "c")
        self.assertIsNone(tui._win_record_key(_win_record(0x79, key_down=False)))

    @unittest.skipIf(os.name == "nt", "POSIX 파이프로 _read_key 검사")
    def test_posix_esc_sequences_for_alt_fkeys_shift_arrows_and_ctrl_z(self):
        def feed(raw):
            r, w = os.pipe()
            os.write(w, raw)
            os.close(w)

            class FakeStdin:
                def fileno(self):
                    return r

            try:
                with mock.patch.object(tui.sys, "stdin", FakeStdin()):
                    return tui._read_key(timeout=0.5)
            finally:
                os.close(r)

        self.assertEqual(feed(b"\x1bc"), "alt+c")
        self.assertEqual(feed(b"\x1bX"), "alt+x")
        self.assertEqual(feed(b"\x1b[21~"), "f10")
        self.assertEqual(feed(b"\x1b[23~"), "f11")
        self.assertEqual(feed(b"\x1b[24~"), "f12")
        self.assertEqual(feed(b"\x1b[1;2D"), "shift+left")
        self.assertEqual(feed(b"\x1b[1;2C"), "shift+right")
        self.assertEqual(feed(b"\x1b[Z"), "shift+tab")
        self.assertEqual(feed(b"\x1a"), "ctrl+z")
        # POSIX Ctrl+I는 Tab(0x09)과 같은 바이트다: Tab은 상위 탭 전환, 찾기는 Alt+I
        self.assertEqual(feed(b"\t"), "tab")
        self.assertEqual(feed(b"\x1b"), "esc")
        # 기존 화살표 매핑은 그대로다
        self.assertEqual(feed(b"\x1b[D"), "left")
        self.assertEqual(feed(b"\x1b[C"), "right")

    def test_shift_arrows_are_view_switch_aliases(self):
        self.assertEqual(tui.view_switch_step("shift+left"), -1)
        self.assertEqual(tui.view_switch_step("shift+right"), 1)
        self.assertIsNone(tui.view_switch_step("left", {"prevView": "h", "nextView": "l"}))
        self.assertIsNone(tui.view_switch_step("shift+left", {"prevView": "h", "nextView": "l"}))
        self.assertIsNone(tui.view_switch_step("alt+c"))

    def test_tab_and_shift_tab_switch_top_level_tabs(self):
        self.assertEqual(tui.tab_view_step("tab"), 1)
        self.assertEqual(tui.tab_view_step("shift+tab"), -1)
        self.assertIsNone(tui.tab_view_step("left"))
        self.assertIsNone(tui.tab_view_step("alt+i"))
        # 탭 전환키는 M11에서도 그리드 이동에 가려지지 않는다(좌우 화살표만 그리드 우선).
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        keys_src = (HERE / "tui_keys.py").read_text(encoding="utf-8")
        self.assertIn("target_view = common_view_target(key, keybindings, cur_view", src)
        self.assertIn('if action == "find":', src)
        self.assertIn("step = tab_view_step(key)", keys_src)
        self.assertIn('key in "123456789"', keys_src)


class M11GridWiringTest(unittest.TestCase):
    def test_render_signature_has_no_dual_panel_argument(self):
        params = inspect.signature(tui.render_m11_frame).parameters
        self.assertNotIn("active_panel", params)
        self.assertIn("roots", params)
        self.assertIn("current_root", params)
        self.assertIn("help_lines", params)

    def test_tui_dispatch_wires_grid_drive_and_decoder(self):
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        self.assertNotIn("m11_active_panel", src)
        self.assertNotIn("active_panel", src)
        for needle in (
            "normalize_m11_key", "m11_display_items", "m11_grid_move", "m11_drive_step",
            "m11_help_lines", "m11_roots_match", "_sync_m11_isig", "termios.ISIG",
            "inner_focus", "common_view_target", "focus_mode=",
            'key in ("[", "]")', 'action == "quit"', 'action == "help"',
            'if entry.get("is_drive"):', 'switch_m11_root(chosen=entry.get("root_path"))',
            "root_gen", "common_view_target",
        ):
            self.assertIn(needle, src, needle)

    def test_tui_m11_has_no_dual_panel_renderer(self):
        src = (HERE / "tui_m11.py").read_text(encoding="utf-8")
        self.assertNotIn("_m11_panel_side", src)
        self.assertNotIn("active_panel", src)
        self.assertNotIn("Left  ", src)
        self.assertNotIn("Right ", src)
        for needle in ("m11_grid_columns", "m11_grid_rows", "m11_display_items", "m11_grid_pos",
                       "m11_grid_index", "m11_drive_step", "normalize_m11_key",
                       "M11_FOOTER_ITEMS"):
            self.assertIn(needle, src, needle)
        self.assertNotIn('"tab": "find"', src)


if __name__ == "__main__":
    unittest.main()
