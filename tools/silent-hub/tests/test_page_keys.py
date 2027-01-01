# Services/SSH/Tasks/Agents 공통 키 처리(선택·Enter) 검사.
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tui_keys  # noqa: E402
import tui_pages  # noqa: E402

STATUS = {
    "services": [{"name": "a", "alive": True, "port": 0, "portOk": False, "expectedOff": False}, {"name": "b", "alive": False, "port": 0, "portOk": False, "expectedOff": False}],
    "sandbox": {"name": "Sandbox", "alive": False, "port": 0, "portOk": False, "expectedOff": False},
    "ssh": {"devices": [{"name": "d1", "ok": True}, {"name": "d2", "ok": False}]},
    "overview": {
        "tasks": [{"name": "t1", "state": "Ready"}, {"name": "t2", "state": "Running"}],
        "processes": [{"name": "p1", "pid": 7}, {"name": "p2", "pid": 8}],
    },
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
        for view in ("ssh", "tasks", "agents"):
            _, action = tui_pages.handle_page_key(view, "enter", 0, STATUS)
            self.assertEqual(action[0], "detail", view)
            self.assertTrue(action[1], view)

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
            self.assertIn("[Enter] 실행", frame, view)


if __name__ == "__main__":
    unittest.main()
