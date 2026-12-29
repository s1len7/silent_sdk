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


class MonitorPageTest(unittest.TestCase):
    def test_alert_newlines_are_escaped(self):
        page = monitor_server.PAGE
        self.assertIn(r"실행 실패\n\n오류:", page)
        self.assertNotIn("실행 실패\n", page)

    def test_no_unterminated_js_string(self):
        js = re.search(r"<script>(.*)</script>", monitor_server.PAGE,
                       re.S).group(1)
        for line in js.splitlines():
            # Odd count of unescaped single quotes = broken string literal.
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
        page = monitor_server.PAGE
        self.assertIn('id="updBtn"', page)
        self.assertIn('id="updMsg"', page)
        self.assertLess(page.index('id="updBtn"'), page.index('id="updMsg"'))
        self.assertLess(page.index('id="updMsg"'), page.index('id="list"'))


if __name__ == "__main__":
    unittest.main()
