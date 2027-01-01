"""인증 문자열 비교 회귀 테스트: 비ASCII 토큰·쿠키가 TypeError로 요청을 죽이지 않고 401/302로 끝난다.

hmac.compare_digest(str, str)는 ASCII가 아닌 문자가 섞이면 TypeError를 낸다.
모니터 서버의 토큰·미디어 토큰·로그인 토큰·쿠키 서명 비교는 UTF-8 바이트로 비교한다.
"""
import http.client
import importlib.util
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

spec = importlib.util.spec_from_file_location("monitor_server_auth_digest", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-auth-digest-token"  # secret-ok
NON_ASCII = "caf\u00e9"  # café


class MonitorAuthDigestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        config = self.dir / "tray-config.json"
        config.write_text(
            json.dumps({"appName": "silent-hub", "services": [], "tui": {"theme": "crt-green"}}),
            encoding="utf-8",
        )
        handler = monitor_server.make_handler(
            str(config), TOKEN, str(self.dir / "monitor-auth.json"), 0)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)
        self.host, self.port = self.httpd.server_address[:2]

    def _stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            data = json.dumps(body).encode("utf-8") if body is not None else None
            hdrs = {"Content-Type": "application/json"} if data is not None else {}
            hdrs.update(headers or {})
            conn.request(method, path, body=data, headers=hdrs)
            resp = conn.getresponse()
            # 302(리다이렉트)는 Content-Length가 없어 HTTP/1.1 keep-alive에서 읽으면 멈춘다.
            raw = resp.read() if resp.getheader("Content-Length") else b""
            return resp.status, resp.getheader("Location"), raw
        finally:
            conn.close()

    def test_secure_equals_handles_non_ascii_and_non_str(self):
        self.assertTrue(monitor_server.secure_equals(TOKEN, TOKEN))
        self.assertTrue(monitor_server.secure_equals(NON_ASCII, NON_ASCII))
        self.assertFalse(monitor_server.secure_equals(NON_ASCII, TOKEN))
        self.assertFalse(monitor_server.secure_equals(None, TOKEN))

    def test_cookie_with_non_ascii_signature_is_rejected(self):
        expiry = int(time.time()) + 3600
        self.assertFalse(monitor_server.cookie_ok(TOKEN, "v1.%d.%s" % (expiry, NON_ASCII)))
        cookie = "%s=v1.%d.%s" % (monitor_server.COOKIE_NAME, expiry, NON_ASCII)
        status, _, raw = self._request("POST", "/api/update", body={}, headers={"Cookie": cookie})
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(raw.decode("utf-8"))["error"], "unauthorized")

    def test_token_query_with_non_ascii_does_not_crash(self):
        status, location, _ = self._request("GET", "/?t=" + urllib.parse.quote(NON_ASCII))
        self.assertEqual(status, 302)
        self.assertEqual(location, "/tui?view=nexus")

    def test_login_token_with_non_ascii_is_unauthorized(self):
        status, _, raw = self._request("POST", "/api/login", body={"token": NON_ASCII})
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(raw.decode("utf-8"))["error"], "unauthorized")

    def test_media_key_with_non_ascii_token_is_unauthorized(self):
        path = "/api/media-key?mt=" + urllib.parse.quote(NON_ASCII)
        status, _, raw = self._request("POST", path, body={})
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(raw.decode("utf-8"))["error"], "unauthorized")


if __name__ == "__main__":
    unittest.main()
