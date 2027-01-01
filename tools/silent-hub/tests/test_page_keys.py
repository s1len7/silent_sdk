# Services/SSH/Tasks/Agents 공통 키 처리(선택·Enter) 검사.
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tui_keys  # noqa: E402
import tui_pages  # noqa: E402
from page_source import page_source  # noqa: E402

STATUS = {
    "services": [{"name": "a", "alive": True, "port": 0, "portOk": False, "expectedOff": False}, {"name": "b", "alive": False, "port": 0, "portOk": False, "expectedOff": False}],
    "sandbox": {"name": "Sandbox", "alive": False, "port": 0, "portOk": False, "expectedOff": False},
    "ssh": {"devices": [{"name": "d1", "ok": True}, {"name": "d2", "ok": False}]},
    "overview": {
        "tasks": [{"name": "t1", "state": "Ready"}, {"name": "t2", "state": "Running"}],
        "processes": [{"name": "p1", "pid": 7}, {"name": "p2", "pid": 8}],
    },
    "reason": {"ok": True, "installed": True, "state": "ok", "source": "mcp list_team",
               "error": "", "members": [
                   {"name": "r1", "status": "online", "unreachable": 0, "tier": "push"},
                   {"name": "r2", "status": "offline", "unreachable": 2, "tier": "pull"},
               ]},
    "scrcpy": {"devices": [
        {"serial": "adb-W1AAA-11111", "kind": "wireless", "address": "192.168.0.11:37001",
         "adbTarget": "adb-W1AAA-11111._adb-tls-connect._tcp", "connected": True},
        {"serial": "U3CCC", "kind": "usb", "address": "U3CCC",
         "adbTarget": "U3CCC", "connected": True},
    ], "error": ""},
}


class NavDirectionTest(unittest.TestCase):
    def test_wasd_arrows_jamo(self):
        cases = {"w": "up", "a": "left", "s": "down", "d": "right",
                 "up": "up", "down": "down", "left": "left", "right": "right",
                 "ㅈ": "up", "ㅁ": "left", "ㄴ": "down", "ㅇ": "right"}
        for key, want in cases.items():
            self.assertEqual(tui_keys.nav_direction(key), want, key)
        self.assertIsNone(tui_keys.nav_direction("q"))


class PageKeyTest(unittest.TestCase):
    def test_all_pages_move_and_wrap(self):
        for view in tui_pages.PAGE_TITLES:
            sel, action = tui_pages.handle_page_key(view, "s", 0, STATUS)
            self.assertEqual((sel, action), (1, None), view)
            sel, _ = tui_pages.handle_page_key(view, "down", sel, STATUS)
            count = len(tui_pages.page_items(view, STATUS))
            self.assertEqual(sel, 2 % count, view)
            sel, _ = tui_pages.handle_page_key(view, "w", 0, STATUS)
            self.assertEqual(sel, count - 1, view)
            sel, _ = tui_pages.handle_page_key(view, "up", 1, STATUS)
            self.assertEqual(sel, 0, view)

    def test_enter_actions(self):
        self.assertEqual(tui_pages.handle_page_key("services", "enter", 1, STATUS),
                         (1, ("toggle", "b")))
        self.assertEqual(tui_pages.handle_page_key("services", "enter", 2, STATUS),
                         (2, ("toggle", "Sandbox")))
        for view in ("ssh", "tasks", "agents", "reason"):
            _, action = tui_pages.handle_page_key(view, "enter", 0, STATUS)
            self.assertEqual(action[0], "detail", view)
            self.assertTrue(action[1], view)
        self.assertEqual(tui_pages.handle_page_key("scrcpy", "enter", 1, STATUS),
                         (1, ("connect", ["U3CCC"])))

    def test_refresh_and_empty(self):
        for view in tui_pages.PAGE_TITLES:
            self.assertEqual(tui_pages.handle_page_key(view, "r", 0, STATUS)[1],
                             ("refresh", None), view)
            self.assertEqual(tui_pages.handle_page_key(view, "enter", 0, {}),
                             (0, None), view)

    def test_render_marks_selected(self):
        for view in tui_pages.PAGE_TITLES:
            frame = tui_pages.render_page_frame(view, STATUS, width=80, height=12,
                                                color=False, selected=1)
            marked = [ln for ln in frame.split("\n") if ln.startswith("> ")]
            self.assertEqual(len(marked), 1, (view, frame))
            if view == "scrcpy":
                self.assertIn("[Enter] 연결", frame, view)
            else:
                self.assertIn("[Enter] 실행", frame, view)


class SelectionEnterAlignmentTest(unittest.TestCase):
    """서버가 강조한 sel 행과 Enter 동작 대상이 같은 항목인지(샌드박스 포함) 검증."""

    def _highlighted(self, frame):
        marked = [ln for ln in frame.split("\n") if ln.startswith("> ")]
        self.assertEqual(len(marked), 1, frame)
        return marked[0]

    def test_every_highlighted_row_is_the_enter_target(self):
        for view in tui_pages.PAGE_TITLES:
            items = tui_pages.page_items(view, STATUS)
            for sel in range(len(items)):
                with self.subTest(view=view, sel=sel):
                    frame = tui_pages.render_page_frame(
                        view, STATUS, width=120, height=24, color=False, selected=sel)
                    label = items[sel].get("name") if view != "scrcpy" else items[sel]["serial"]
                    self.assertIn(label, self._highlighted(frame))
                    got_sel, action = tui_pages.handle_page_key(view, "enter", sel, STATUS)
                    self.assertEqual(got_sel, sel)
                    if view == "services":
                        self.assertEqual(action, ("toggle", items[sel]["name"]))
                    elif view == "scrcpy":
                        self.assertEqual(action, ("connect", [items[sel]["serial"]]))
                    else:
                        self.assertEqual(action[0], "detail")
                        self.assertIn(items[sel]["name"], action[1])

    def test_sandbox_is_last_row_and_over_range_sel_clamps_together(self):
        items = tui_pages.page_items("services", STATUS)
        self.assertEqual([i["name"] for i in items], ["a", "b", "Sandbox"])
        frame = tui_pages.render_page_frame(
            "services", STATUS, width=120, height=24, color=False, selected=99)
        self.assertIn("Sandbox", self._highlighted(frame))
        sel, action = tui_pages.handle_page_key("services", "enter", 99, STATUS)
        self.assertEqual(sel, len(items) - 1)
        self.assertEqual(action, ("toggle", "Sandbox"))


class PageSelMetaTest(unittest.TestCase):
    """프레임 응답의 page 메타가 그 프레임에 강조된 행과 같은 스냅샷인지 검증."""

    def test_meta_item_matches_rendered_highlight_including_sandbox(self):
        import web.tui_page as tui_page
        old = tui_page._status_snapshot
        tui_page._status_snapshot = STATUS
        try:
            meta = tui_page.page_sel_meta("services", 99)
            frame = tui_page.render("services", 0, 120, 24, "IDLE",
                                    page_selected=99)
        finally:
            tui_page._status_snapshot = old
        self.assertEqual(meta["view"], "services")
        self.assertEqual(meta["count"], 3)
        self.assertEqual(meta["sel"], 2)
        self.assertEqual(meta["item"]["name"], "Sandbox")
        self.assertIn("Sandbox", [ln for ln in frame.split("\n") if ln.startswith("> ")][0])
        self.assertIsNone(tui_page.page_sel_meta("nexus", 0))


class WebPageSelectionTest(unittest.TestCase):
    """웹 Services 페이지도 같은 선택 상태 하나와 같은 항목 목록을 쓰는지 검증."""

    def setUp(self):
        self.page = page_source()

    def test_single_selection_state_has_no_duplicate_key_handler(self):
        # page_boot.js의 별도 tuiSel/키 핸들러가 남아 있지 않다
        self.assertNotIn("tuiSel", self.page)
        self.assertNotIn("tuiServices", self.page)
        self.assertEqual(self.page.count("pageStep(-1)"), 1)
        self.assertEqual(self.page.count("pageStep(1)"), 1)
        self.assertEqual(self.page.count("function pageEnter()"), 1)
        self.assertEqual(self.page.count("pageEnter();"), 1)

    def test_web_item_list_matches_server_page_items(self):
        # services 목록 뒤에 샌드박스를 붙여 서버 tui_pages.page_items와 순서를 맞춘다
        self.assertIn("items.push(st.sandbox)", self.page)
        for name in ('v === \'ssh\'', 'v === \'tasks\'', 'v === \'agents\'', "st.ssh",
                     "st.overview"):
            self.assertIn(name, self.page)
        # Enter는 화면에 그려진 프레임과 같은 스냅샷의 강조 항목(pageMeta.item)을 쓴다
        self.assertIn("pageMeta && pageMeta.view === view", self.page)
        self.assertIn("(meta && meta.item) || pageItems(view)[pageSel]", self.page)
        self.assertIn("if (fr.page) pageMeta = fr.page", self.page)
        self.assertIn("monAct(sv.name, 'start')", self.page)
        # 예전 무제한 증가(pageSel += 1)와 중복 선택 값(tuiSel) 없이 범위 안으로 자른다
        self.assertNotIn("pageSel += 1", self.page)
        self.assertIn("Math.min(pageSel + step, n - 1)", self.page)


class PageServiceLookupTest(unittest.TestCase):
    def test_find_page_service_uses_unfiltered_status(self):
        self.assertEqual(tui_pages.find_page_service(STATUS, "b")["name"], "b")
        self.assertEqual(tui_pages.find_page_service(STATUS, "Sandbox")["name"], "Sandbox")
        self.assertIsNone(tui_pages.find_page_service(STATUS, "missing"))
        self.assertIsNone(tui_pages.find_page_service({}, "a"))

    def test_tui_page_message_reset_and_unfiltered_toggle(self):
        tui_src = (HERE / "tui.py").read_text(encoding="utf-8")
        apply_view = tui_src[tui_src.index("def apply_view(view_name):"):tui_src.index("def _shell_flags():")]
        self.assertIn("page_selected = 0", apply_view)
        self.assertIn('page_message = ""', apply_view)
        # 페이지 토글 대상은 Monitor 필터를 적용한 services가 아닌 status 원본에서 찾는다
        self.assertIn("svc = find_page_service(status, value)", tui_src)
        self.assertNotIn('for x in services if x["name"] == value', tui_src)
        self.assertIn('page_message = f"{value}: 처리 중"', tui_src)
        # 비동기 토글·새로고침이 끝나면 남아 있던 페이지 문구를 지운다
        done_loop = tui_src[tui_src.index("for msg, new_status, new_update in done:"):
                            tui_src.index('for svc in status.get("services")')]
        self.assertIn('if page_message == "새로고침 중":', done_loop)
        self.assertIn('if page_message in (f"{name}: Processing...", f"{name}: 처리 중"):', done_loop)
        # 백그라운드 상태 폴링 결과는 명시적 새로고침 완료로 보지 않는다
        self.assertIn('if refreshing and (msg == "Refreshed" or (msg and msg.startswith("failed:"))):',
                      done_loop)
        # 완료 결과는 작업 이름으로 구분해 다른 서비스의 대기·안내를 건드리지 않는다
        pending_loop = done_loop[done_loop.index("for name in list(pending):"):]
        self.assertIn('if msg.startswith(name + ":"):', pending_loop)
        self.assertNotIn('msg.startswith("failed:")', pending_loop)
        self.assertIn('if ": failed: " in msg:', pending_loop)
        self.assertIn('page_message = "" if msg == "Refreshed" else msg', done_loop)
        self.assertIn("run_bg(fn, svc_name)", tui_src)
        self.assertIn("def run_bg(fn, label=None):", tui_src)
        self.assertIn("if label is not None else", tui_src)

    def test_render_keeps_notice_row_when_rows_overflow(self):
        services = [{"name": f"svc{i}", "alive": True, "port": 0, "portOk": False,
                     "expectedOff": False} for i in range(15)]
        status = {"services": services, "sandbox": STATUS["sandbox"],
                  "ssh": {}, "overview": {}}
        frame = tui_pages.render_page_frame("services", status, width=80, height=12,
                                            color=False, message="svc0: Processing...")
        lines = frame.split("\n")
        self.assertEqual(len(lines), 12)
        self.assertIn("svc0: Processing...", lines[-1])

    def test_render_scrolls_to_selected_row_while_keeping_notice(self):
        services = [{"name": f"svc{i}", "alive": True, "port": 0, "portOk": False,
                     "expectedOff": False} for i in range(15)]
        status = {"services": services, "sandbox": STATUS["sandbox"],
                  "ssh": {}, "overview": {}}
        frame = tui_pages.render_page_frame("services", status, width=80, height=12,
                                            color=False, selected=15,
                                            message="svc0: Processing...")
        lines = frame.split("\n")
        self.assertEqual(len(lines), 12)
        self.assertIn("svc0: Processing...", lines[-1])
        self.assertTrue(lines[-2].startswith("> "), lines)
        self.assertIn("Sandbox", lines[-2])
        # 빈 SSH 목록에서는 표시할 항목이 없으므로 헤더를 선택 행으로 강조하지 않는다
        empty_ssh = tui_pages.render_page_frame("ssh", {"ssh": {"state": "none", "devices": []}},
                                                width=80, height=12, color=False)
        self.assertNotIn("> ", empty_ssh)


class SelectedRowHighlightTest(unittest.TestCase):
    """선택 행은 배지 색 종료(\x1b[0m)에 배경이 끊기지 않고 줄 끝까지 배경이 칠해진다."""

    def _selected_line(self, frame):
        marked = [ln for ln in frame.split("\n") if ln.startswith("> ")]
        self.assertEqual(len(marked), 1, frame)
        return marked[0]

    def test_selected_row_background_runs_full_width(self):
        from tui_style import _bg_fg_code, _disp_width, _theme_palette
        pal = _theme_palette(None)
        sel = f"\x1b[{_bg_fg_code(pal['sel_bg'], pal['sel_fg'], True)}m"
        for view in ("services", "ssh", "tasks", "agents"):
            with self.subTest(view=view):
                frame = tui_pages.render_page_frame(view, STATUS, width=60, height=16,
                                                    color=True, selected=0)
                line = self._selected_line(frame)
                self.assertTrue(line.startswith("> " + sel), line)
                self.assertTrue(line.endswith("\x1b[0m"), line)
                # 강조 시작과 끝 사이에 배경을 끊는 reset이 없다
                body = line[len("> ") + len(sel):-len("\x1b[0m")]
                self.assertNotIn("\x1b[0m", body, line)
                # 줄 끝까지 배경이 칠해지고, 배경 뒤에 빈칸 패딩이 남지 않는다
                self.assertEqual(_disp_width(line), 60, line)

    def test_empty_ssh_list_has_no_highlight_with_color(self):
        frame = tui_pages.render_page_frame(
            "ssh", {"ssh": {"state": "none", "devices": []}},
            width=60, height=12, color=True)
        self.assertNotIn("> ", frame)
        self.assertNotIn("\x1b[48;", frame)


class PageHintTest(unittest.TestCase):
    """하단 안내: 콘솔은 R 새로고침을 안내하고, 웹은 R이 비 토글이라 안내하지 않는다."""

    def test_console_hint_mentions_refresh(self):
        frame = tui_pages.render_page_frame("services", STATUS, width=80, height=12,
                                            color=False)
        self.assertTrue(any("[R] 새로고침" in ln for ln in frame.split("\n")), frame)

    def test_web_frame_hint_omits_console_only_refresh_key(self):
        # 웹의 R 키는 새로고침이 아니라 비 토글에 묶여 있다
        self.assertIn("e.key === 'r' || e.key === 'R') document.getElementById('rain').click()",
                      page_source())
        import web.tui_page as tui_page
        old = tui_page._status_snapshot
        tui_page._status_snapshot = STATUS
        try:
            frame = tui_page.render("services", 0, 80, 12, "IDLE", page_selected=0)
        finally:
            tui_page._status_snapshot = old
        self.assertTrue(any("[Enter] 실행" in ln for ln in frame.split("\n")), frame)
        self.assertNotIn("[R]", frame)


if __name__ == "__main__":
    unittest.main()
