"""설정 기반 화면 전환키(기본 ←/→) TUI·웹 공통화 단위 테스트.

- core.load_tui_keybindings: 기본값·tray-config.json 오버라이드·잘못된 설정 폴백
- core.VIEW_ORDER / core.step_view: 끝→처음 wrap-around 순환
- 키 입력 3경로: ReadConsoleInputW VK 0x25/0x27, msvcrt K/M·ESC[C/D, POSIX [C/[D
- tui.view_switch_step · tui.nexus_allows_view_switch
- web: tui_page.page_html SS.keybindings 주입, page.html 참조
"""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core  # noqa: E402
import tui  # noqa: E402
import web.tui_page as tui_page  # noqa: E402


class LoadTuiKeybindingsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _write(self, data, name="tray-config.json"):
        path = self.tmp / name
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def test_defaults_when_config_missing(self):
        self.assertEqual(core.load_tui_keybindings(config_path=str(self.tmp / "absent.json")),
                         {"prevView": "left", "nextView": "right"})
        self.assertEqual(core.load_tui_keybindings(base_dir=str(self.tmp)),
                         {"prevView": "left", "nextView": "right"})
        self.assertEqual(core.DEFAULT_TUI_KEYBINDINGS, {"prevView": "left", "nextView": "right"})

    def test_defaults_when_config_is_invalid_or_partial_shape(self):
        cases = [
            "not json at all",
            "[]",
            json.dumps({"services": []}),
            json.dumps({"tui": "oops"}),
            json.dumps({"tui": {"keybindings": ["left", "right"]}}),
        ]
        for raw in cases:
            with self.subTest(raw=raw):
                path = self._write(raw)
                self.assertEqual(core.load_tui_keybindings(config_path=path),
                                 core.DEFAULT_TUI_KEYBINDINGS)

    def test_user_override_merges_with_defaults(self):
        path = self._write({"tui": {"keybindings": {"prevView": "h", "nextView": "l"}}})
        self.assertEqual(core.load_tui_keybindings(config_path=path),
                         {"prevView": "h", "nextView": "l"})
        path = self._write({"tui": {"keybindings": {"prevView": "["}}})
        self.assertEqual(core.load_tui_keybindings(config_path=path),
                         {"prevView": "[", "nextView": "right"})

    def test_invalid_value_falls_back_per_key(self):
        path = self._write({"tui": {"keybindings": {"prevView": "", "nextView": 123}}})
        self.assertEqual(core.load_tui_keybindings(config_path=path),
                         {"prevView": "left", "nextView": "right"})
        path = self._write({"tui": {"keybindings": {"prevView": None, "nextView": "  k  "}}})
        self.assertEqual(core.load_tui_keybindings(config_path=path),
                         {"prevView": "left", "nextView": "k"})

    def test_base_dir_resolves_tray_config_json(self):
        (self.tmp / "tray-config.json").write_text(
            json.dumps({"tui": {"keybindings": {"prevView": "j", "nextView": "k"}}}),
            encoding="utf-8")
        self.assertEqual(core.load_tui_keybindings(base_dir=str(self.tmp)),
                         {"prevView": "j", "nextView": "k"})

    def test_repo_config_declares_left_right_without_dropping_existing_keys(self):
        cfg = json.loads((ROOT / "tray-config.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(cfg["tui"]["keybindings"], {"prevView": "left", "nextView": "right"})
        for key in ("appName", "services", "voice", "sshStatus", "youtube"):
            self.assertIn(key, cfg)
        self.assertEqual(core.load_tui_keybindings(config_path=str(ROOT / "tray-config.json")),
                         {"prevView": "left", "nextView": "right"})


class ViewOrderTest(unittest.TestCase):
    def test_view_order_constants(self):
        # 11탭(Nexus·Services·Storage·SSH·Tasks·Agents·Reason·Phones·M11·Macros·Settings) 순환.
        # 구 Monitor 탭은 Services로 흡수됐고, Storage는 독립 탭이다.
        self.assertEqual(core.VIEW_ORDER,
                         ("nexus", "services", "storage", "ssh", "tasks", "agents",
                          "reason", "scrcpy", "m11", "macros", "settings"))
        self.assertNotIn("monitor", core.VIEW_ORDER)
        self.assertNotIn("repo_size", core.VIEW_ORDER)
        self.assertNotIn("screensaver", core.VIEW_ORDER)

    def test_forward_cycle_wraps_end_to_start(self):
        seq = [core.step_view("nexus", 1, core.VIEW_ORDER)]
        for _ in range(len(core.VIEW_ORDER) - 1):
            seq.append(core.step_view(seq[-1], 1, core.VIEW_ORDER))
        self.assertEqual(seq, ["services", "storage", "ssh", "tasks", "agents", "reason",
                              "scrcpy", "m11", "macros", "settings", "nexus"])
        self.assertEqual(core.step_view("settings", 1), "nexus")

    def test_backward_cycle_wraps_start_to_end(self):
        self.assertEqual(core.step_view("nexus", -1), "settings")
        self.assertEqual(core.step_view("services", -1), "nexus")
        self.assertEqual(core.step_view("storage", -1), "services")
        self.assertEqual(core.step_view("macros", -1), "m11")
        self.assertEqual(core.step_view("reason", -1), "agents")
        self.assertEqual(core.step_view("scrcpy", -1), "reason")
        self.assertEqual(core.step_view("settings", -1), "macros")

    def test_legacy_view_aliases_keep_navigation_working(self):
        # 전환 호환: 구 Monitor(main·monitor) → Services, 구 Storage(repo·repo_size) → Storage
        self.assertEqual(core.VIEW_ALIASES, {"main": "services", "monitor": "services",
                                             "repo": "storage", "repo_size": "storage"})
        self.assertEqual(core.normalize_view("monitor"), "services")
        self.assertEqual(core.normalize_view("main"), "services")
        self.assertEqual(core.normalize_view("repo"), "storage")
        self.assertEqual(core.step_view("monitor", 1), "storage")
        self.assertEqual(core.step_view("backend", 1), "nexus")

    def test_unknown_view_falls_back_to_first(self):
        self.assertEqual(core.step_view("nope", 1), "nexus")
        self.assertEqual(core.step_view("screensaver", 1), "nexus")


class ViewSwitchStepTest(unittest.TestCase):
    def test_default_bindings(self):
        self.assertEqual(tui.view_switch_step("left"), -1)
        self.assertEqual(tui.view_switch_step("right"), 1)
        for key in ("up", "down", "enter", "a", "esc", "", None):
            self.assertIsNone(tui.view_switch_step(key), key)

    def test_custom_bindings_replace_arrows(self):
        kb = {"prevView": "h", "nextView": "l"}
        self.assertEqual(tui.view_switch_step("h", kb), -1)
        self.assertEqual(tui.view_switch_step("l", kb), 1)
        self.assertEqual(tui.view_switch_step("ㅗ", kb), -1)  # 두벌식 IME ㅗ = h
        self.assertIsNone(tui.view_switch_step("left", kb))
        self.assertIsNone(tui.view_switch_step("right", kb))

    def test_blank_or_broken_binding_uses_default(self):
        self.assertEqual(tui.view_switch_step("left", {"prevView": "", "nextView": None}), -1)
        self.assertEqual(tui.view_switch_step("right", {}), 1)
        self.assertEqual(tui.view_switch_step("left", "bad"), -1)

    def test_nexus_focus_guard(self):
        # 채팅 입력란 포커스 중(최소화 아님)에는 방향키를 화면 전환에 쓰지 않는다
        self.assertFalse(tui.nexus_allows_view_switch(True, False))
        # 블러 상태(포커스 없음) 또는 최소화 상태에서는 화면 전환 허용
        self.assertTrue(tui.nexus_allows_view_switch(False, False))
        self.assertTrue(tui.nexus_allows_view_switch(False, True))
        self.assertTrue(tui.nexus_allows_view_switch(True, True))


def _win_key_record(vk, char="\x00", key_down=True):
    record = tui._WinInputRecord()
    record.EventType = tui.WIN_KEY_EVENT
    record.Event.KeyEvent.bKeyDown = key_down
    record.Event.KeyEvent.wRepeatCount = 1
    record.Event.KeyEvent.wVirtualKeyCode = vk
    record.Event.KeyEvent.uChar = char
    return record


class _FakeMsvcrt:
    """msvcrt 대역: timeline의 None은 아직 도착하지 않은 간격, 문자열은 한 글자씩 도착."""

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


class ArrowKeyInputPathsTest(unittest.TestCase):
    def test_windows_native_vk_left_right_map_to_left_right(self):
        self.assertEqual(tui.WIN_VK_TO_KEY[0x25], "left")
        self.assertEqual(tui.WIN_VK_TO_KEY[0x27], "right")
        self.assertEqual(tui._win_record_key(_win_key_record(0x25)), "left")
        self.assertEqual(tui._win_record_key(_win_key_record(0x27)), "right")
        # 키 뗌 이벤트와 기존 상하 방향은 그대로
        self.assertIsNone(tui._win_record_key(_win_key_record(0x25, key_down=False)))
        self.assertEqual(tui._win_record_key(_win_key_record(0x26)), "up")
        self.assertEqual(tui._win_record_key(_win_key_record(0x28)), "down")

    def _msvcrt_key(self, timeline):
        fake = _FakeMsvcrt(timeline)
        with mock.patch.object(tui, "msvcrt", fake, create=True):
            return tui._win_read_msvcrt_key(0.5)

    def test_windows_msvcrt_scan_codes_k_and_m(self):
        self.assertEqual(self._msvcrt_key(["\x00", "K"]), "left")
        self.assertEqual(self._msvcrt_key(["\xe0", "K"]), "left")
        self.assertEqual(self._msvcrt_key(["\x00", "M"]), "right")
        self.assertEqual(self._msvcrt_key(["\xe0", "M"]), "right")

    def test_windows_msvcrt_esc_sequences(self):
        self.assertEqual(self._msvcrt_key(["\x1b", "[", "D"]), "left")
        self.assertEqual(self._msvcrt_key(["\x1b", "[", "C"]), "right")
        self.assertEqual(self._msvcrt_key(["\x1b", "[", "A"]), "up")
        self.assertEqual(self._msvcrt_key(["\x1b", "[", "B"]), "down")

    @unittest.skipIf(os.name == "nt", "POSIX 파이프로 _read_key 검사")
    def test_posix_read_key_esc_sequences(self):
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

        self.assertEqual(feed(b"\x1b[D"), "left")
        self.assertEqual(feed(b"\x1b[C"), "right")
        self.assertEqual(feed(b"\x1b[A"), "up")
        self.assertEqual(feed(b"\x1b[B"), "down")

    @unittest.skipIf(os.name == "nt", "POSIX 파이프로 _read_key 검사")
    def test_posix_read_key_does_not_use_buffered_stdin_read(self):
        # 버퍼 IO(sys.stdin.read)와 select를 섞으면 한 덩어리로 온 ESC [ C의 나머지가 버퍼에 남아
        # esc·'['·'C'로 쪼개진다. fd에서 직접 읽어 화살표 시퀀스가 한 번에 파싱돼야 한다.
        def feed(raw):
            r, w = os.pipe()
            os.write(w, raw)
            os.close(w)

            class BufferedStdin:
                def fileno(self):
                    return r

                def read(self, n):
                    raise AssertionError("buffered sys.stdin.read must not be used")

            try:
                with mock.patch.object(tui.sys, "stdin", BufferedStdin()):
                    return tui._read_key(timeout=0.5)
            finally:
                os.close(r)

        self.assertEqual(feed(b"\x1b[C"), "right")
        self.assertEqual(feed(b"\x1b[D"), "left")
        self.assertEqual(feed(b"\x1b[<0;73;20M"), "click")
        self.assertEqual(tui.last_mouse_position(), (73, 20))
        # 멀티바이트 글자(한글)도 UTF-8로 온전히 읽는다
        self.assertEqual(feed("한".encode("utf-8")), "한")


class WebViewSwitchTest(unittest.TestCase):
    @staticmethod
    def _ss(html):
        idx = html.index("SS = ") + len("SS = ")
        ss, _ = json.JSONDecoder().raw_decode(html[idx:])
        return ss

    def test_page_html_injects_keybindings_into_ss_json(self):
        ss = self._ss(tui_page.page_html(8777))
        self.assertEqual(ss["keybindings"], {"prevView": "left", "nextView": "right"})

    def test_ss_views_have_no_screensaver_and_match_tab_buttons(self):
        # 숫자키 n은 SS.views[n-1]을 setView하므로 views는 실제 data-view 버튼과 1:1이어야 한다
        html = tui_page.page_html(8777)
        ss = self._ss(html)
        buttons = re.findall(r'<button[^>]*data-view="([^"]+)"', html)
        self.assertNotIn("screensaver", ss["views"])
        self.assertTrue(buttons)
        self.assertEqual(ss["views"], buttons)

    def test_number_key_handler_bounds_to_existing_views(self):
        # 5개 탭만 있을 때 6을 누르면 없는 뷰의 버튼을 찾아 TypeError가 나므로 범위를 views 길이로 묶는다
        page = tui_page.build_page_source()
        self.assertNotIn("e.key <= '6'", page)
        self.assertIn("e.key <= String(VIEWS.length)", page)

    def test_page_html_honors_custom_config_path(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "tray-config.json"
            cfg.write_text(json.dumps({"tui": {"keybindings": {"prevView": "h", "nextView": "l"}}}),
                           encoding="utf-8")
            ss = self._ss(tui_page.page_html(8777, config_path=str(cfg)))
            self.assertEqual(ss["keybindings"], {"prevView": "h", "nextView": "l"})

    def test_page_html_reads_keybindings_from_single_source_in_tui_page(self):
        text = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        self.assertIn("core.load_tui_keybindings", text)
        self.assertIn("core.load_tui_keybindings(config_path=config_path, base_dir=TRAY)", text)

    def test_page_html_references_ss_keybindings_and_maps_event_keys(self):
        page = tui_page.build_page_source()
        self.assertIn("SS.keybindings", page)
        self.assertIn("KEYBINDINGS.prevView", page)
        self.assertIn("KEYBINDINGS.nextView", page)
        self.assertIn("function toEventKey", page)
        self.assertIn("ArrowLeft", page)
        self.assertIn("ArrowRight", page)
        self.assertIn("function cycleView", page)
        self.assertIn("function isTypingTarget", page)
        self.assertIn("e.preventDefault(); cycleView(-1)", page)
        self.assertIn("e.preventDefault(); cycleView(1)", page)
        self.assertIn("document.querySelectorAll('.bar [data-view]')", page)
        # 입력란 포커스 중에는 화면 전환키를 가로채지 않는다
        self.assertIn("!isTypingTarget(e.target) && !isTypingTarget(document.activeElement)", page)
        self.assertIn("tag === 'input' || tag === 'textarea'", page)


class TuiWiringTest(unittest.TestCase):
    def test_run_tui_loads_keybindings_and_switches_views(self):
        src = (ROOT / "tui.py").read_text(encoding="utf-8")
        self.assertIn("keybindings = core.load_tui_keybindings(config_path=config_path, base_dir=base_dir)", src)
        self.assertIn("def apply_view(view_name):", src)
        self.assertIn("view_switch_step(key, keybindings)", src)
        self.assertIn("nexus_allows_view_switch(nexus_focused, nexus_minimized)", src)
        self.assertIn('common_view_target(key, keybindings, "nexus", blocked=nexus_blocked)', src)
        self.assertIn('core.step_view("screensaver", step)', src)
        self.assertIn('cur_view = (page_view or ("storage" if storage_view', src)
        self.assertIn('target_view = common_view_target(key, keybindings, cur_view', src)
        self.assertIn('apply_view(target_view)', src)
        # Storage는 독립 Storage 탭이고 ←/→는 11탭을 돈다(구 Monitor 별칭은 Services로)
        self.assertIn('APP_SHELL_VIEW_ALIASES', src)
        self.assertEqual([t["view"] for t in tui.APP_SHELL_TABS],
                         ["nexus", "services", "storage", "ssh", "tasks", "agents", "reason",
                          "scrcpy", "m11", "macros", "settings"])
        # repo_size 뷰: ←/→는 화면 전환, 폴더 이동은 Enter/l·Backspace/h 유지
        self.assertIn('elif (is_control_key(key, "enter") or kl == "l") and entries:', src)
        self.assertIn('elif kl in ("h", "backspace") and repo_path_parts:', src)

    def test_run_tui_has_no_undrawn_art_plumbing(self):
        # 실루엣/그림 아트는 계산만 되고 그려지지 않았다: 설정·CLI·렌더 인자를 남기지 않는다
        src = (ROOT / "tui.py").read_text(encoding="utf-8")
        for gone in ("screensaverImage", "--screensaver-img", "load_screensaver_art",
                     "art_lines", "custom_art"):
            self.assertNotIn(gone, src)
        saver_src = (ROOT / "tui_screensaver.py").read_text(encoding="utf-8")
        for gone in ("AGENT_SILHOUETTE", "load_screensaver_art", "art_lines"):
            self.assertNotIn(gone, saver_src)

    def test_render_nexus_frame_passes_empty_vui_hint(self):
        # Nexus VUI에는 스크린세이버 전용 힌트([Space]상태·[Esc]복귀)를 그리지 않는다
        with mock.patch.object(tui, "render_vui_frame", return_value="x") as rs:
            tui.render_nexus_frame(width=80, height=24, frame_no=3, color=False)
        self.assertEqual(rs.call_args.kwargs["hint"], "")
        self.assertNotIn("art_lines", rs.call_args.kwargs)
        frame = tui.ANSI_RE.sub("", tui.render_nexus_frame(width=100, height=24, frame_no=3, color=False))
        self.assertNotIn("[Space]상태", frame)
        self.assertNotIn(tui.SS_HINT_SUFFIX, frame)

    def test_render_nexus_frame_keeps_positional_signature_compatible(self):
        # 기존 호출(위치 인자 14개까지)이 그대로 동작해야 한다
        frame = tui.render_nexus_frame(78, 24, 0, [], False, "PROCESSING", True, True, None,
                                       ["hi"], "", True, False, None)
        self.assertIsInstance(frame, str)

    def test_all_three_key_paths_map_left_and_right(self):
        src = (ROOT / "tui.py").read_text(encoding="utf-8")
        self.assertIn('0x25: "left"', src)
        self.assertIn('0x27: "right"', src)
        self.assertIn('"K": "left", "M": "right"', src)
        self.assertIn('"[D": "left", "[C": "right"', src)
        # msvcrt 폴백·POSIX 경로가 같은 ESC 시퀀스 디코더를 쓴다(Alt+문자·F10~F12·Shift+화살표 포함)
        self.assertGreaterEqual(src.count("return _decode_esc_sequence(seq)"), 2)


if __name__ == "__main__":
    unittest.main()
