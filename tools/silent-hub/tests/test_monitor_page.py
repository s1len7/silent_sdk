# PAGE is a plain (non-raw) Python string, so a JS escape like '\n' in an
# alert() becomes a real newline inside a single-quoted JS string, which is
# a SyntaxError that kills the whole page script ("불러오는 중…" forever).
# Guard: alert strings must carry the escaped form \\n in the served page.
import importlib.util
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "monitor_server", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)


from page_source import page_source  # noqa: E402


class MonitorPageTest(unittest.TestCase):
    def _page(self):
        return page_source()

    def test_assets_are_inlined_into_served_page(self):
        # page.html은 셸이고 page.css·page_*.js가 자리표시자에 그대로 끼워져야 한다
        import web.tui_page as tui_page  # page_source 헬퍼가 web 루트를 sys.path에 넣어 둠
        web_dir = HERE / "web"
        page = tui_page.build_page_source()
        self.assertNotIn("__PAGE_CSS__", page)
        self.assertNotIn("__PAGE_JS__", page)
        self.assertIn((web_dir / "page.css").read_text(encoding="utf-8"), page)
        for name in tui_page.PAGE_JS_FILES:
            self.assertIn((web_dir / name).read_text(encoding="utf-8"), page)
        self.assertEqual(page, self._page())

    def test_alert_newlines_are_escaped(self):
        page = self._page()
        self.assertNotIn("실행 실패\n", page)

    def test_no_unterminated_js_string(self):
        js = re.search(r"<script>(.*)</script>", self._page(), re.S).group(1)
        for line in js.splitlines():
            stripped = line.strip()
            if stripped.startswith("//"):
                continue
            # Ignore single quotes inside JS double-quoted strings / comments.
            if stripped.startswith('"') or stripped.startswith("*"):
                continue
            self.assertEqual(line.count("'") % 2, 0, line)

    def test_tailscale_header_trust_boundary(self):
        fn = monitor_server.tailscale_user_ok
        allowed = {"alice@example.com"}
        self.assertTrue(fn("127.0.0.1", "Alice@Example.com", allowed))
        self.assertTrue(fn("::1", "alice@example.com", allowed))
        self.assertFalse(fn("192.0.2.10", "alice@example.com", allowed))
        self.assertFalse(fn("127.0.0.1", "bob@example.com", allowed))
        self.assertFalse(fn("127.0.0.1", "alice@example.com", set()))

    def test_os_auth_disabled_by_default_and_safe(self):
        self.assertFalse(monitor_server.verify_os_password("u", "p"))
        self.assertFalse(monitor_server.verify_os_password("u", "p", allow_os_auth=False))
        self.assertFalse(monitor_server.verify_os_password("", "p", allow_os_auth=True))
        self.assertFalse(monitor_server.verify_os_password("u", "", allow_os_auth=True))

    def test_update_message_is_inside_upd_box(self):
        page = self._page()
        self.assertIn('id="monUpdBtn"', page)
        self.assertIn('id="monUpdMsg"', page)
        self.assertLess(page.index('id="monUpdBtn"'), page.index('id="monUpdMsg"'))
        # 업데이트 메시지는 Services 탭의 #monUpd 박스 안, 다음 섹션(Storage 탭) 앞에 온다
        services = page[page.index('<div id="services">'):page.index('<div id="storage">')]
        self.assertIn('id="monUpd"', services)
        box = services[services.index('id="monUpd"'):]
        self.assertIn('id="monUpdMsg"', box)
        self.assertLess(page.index('id="monUpdMsg"'), page.index('<div id="storage">'))


if __name__ == "__main__":
    unittest.main()
