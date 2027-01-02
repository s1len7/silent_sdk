"""monitor-server 경계 보호·GET 실패 가시성 회귀 테스트.

- 핸들러 소켓 타임아웃: 헤더만 보내고 멈춘 느린 클라이언트가 스레드·FD를 무기한 잡지 않는다
- read_json 본문 상한: 과대 Content-Length → 413, 비숫자·음수 Content-Length → 400,
  모두 본문을 메모리로 읽기 전에 응답한다. 정상 크기 본문은 그대로 처리한다
- 인증이 필요한 POST 라우트는 본문을 읽기 전에 401로 거부한다(과대 Content-Length여도 401)
- GET 예외 경로가 기존 응답 형식을 유지하면서 silent_log로 마스킹된 오류를 남긴다.
  `/api/ultron/history`는 빈 목록을 유지하되 연결 거부와 그 밖의 오류를 구분해 기록한다
"""
import importlib.util
import json
import socket
import sys
import tempfile
import threading
import unittest
import urllib.error
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

spec = importlib.util.spec_from_file_location(
    "monitor_server_guards", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-monitor-guards-token"  # secret-ok


class _ServerCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        self.config.write_text(json.dumps({
            "appName": "silent-hub", "services": [], "tui": {"theme": "crt-green"},
        }), encoding="utf-8")
        self.handler = monitor_server.make_handler(
            str(self.config), TOKEN, str(self.dir / "monitor-auth.json"), 0)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self.handler)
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
        conn = HTTPConnection(self.host, self.port, timeout=5)
        try:
            data = json.dumps(body).encode("utf-8") if body is not None else None
            hdrs = {"Content-Type": "application/json"} if data is not None else {}
            hdrs.update(headers or {})
            conn.request(method, path, body=data, headers=hdrs)
            resp = conn.getresponse()
            raw = resp.read()
            return resp.status, json.loads(raw.decode("utf-8")), resp
        finally:
            conn.close()

    def _post_headers_only(self, path, content_length, extra_headers=None):
        """Content-Length만 보내고 본문은 보내지 않은 채 서버 응답을 받는다.

        서버가 본문을 읽으려 하면 클라이언트 타임아웃(5초)에 걸려 테스트가 실패한다.
        """
        conn = HTTPConnection(self.host, self.port, timeout=5)
        try:
            conn.putrequest("POST", path)
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", content_length)
            for key, value in (extra_headers or {}).items():
                conn.putheader(key, value)
            conn.endheaders()
            resp = conn.getresponse()
            raw = resp.read()
            return resp.status, json.loads(raw.decode("utf-8")), resp
        finally:
            conn.close()


class HandlerTimeoutTest(_ServerCase):
    def test_silent_log_writes_to_file_for_headless_pythonw(self):
        # pythonw 헤드리스에서는 stderr가 버려지므로 GET 실패 로그는
        # tmp/logs/monitor-server.log 파일로 남아야 한다 (이슈 #200 실기 확인).
        # import만으로는 켜지지 않고 main()의 configure_log_file()에서 켜진다.
        self.assertTrue(
            str(monitor_server.LOG_FILE).replace("\\", "/")
            .endswith("tmp/logs/monitor-server.log"))
        old = monitor_server.silent_log._config["file"]
        try:
            monitor_server.configure_log_file()
            self.assertEqual(monitor_server.silent_log._config["file"],
                             str(monitor_server.LOG_FILE))
        finally:
            monitor_server.silent_log.configure(module="silent-hub", file=old)

    def test_handler_sets_socket_timeout(self):
        self.assertEqual(self.handler.timeout, monitor_server.REQUEST_TIMEOUT_SECONDS)
        self.assertGreaterEqual(self.handler.timeout, 10)
        self.assertLessEqual(self.handler.timeout, 30)

    def test_slow_client_sending_headers_is_disconnected(self):
        # 실제 소켓에 Handler.timeout이 걸리는지 짧은 값으로 재현한다
        class ShortTimeoutHandler(self.handler):
            timeout = 0.2

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), ShortTimeoutHandler)
        httpd.daemon_threads = True
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            host, port = httpd.server_address[:2]
            with socket.create_connection((host, port), timeout=5) as sock:
                sock.sendall(b"GET /api/status HTTP/1.1\r\nHost: 127.0.0.1\r\n")
                sock.settimeout(5)
                # 헤더를 끝내지 않으면 타임아웃으로 서버가 연결을 닫는다
                self.assertEqual(sock.recv(1024), b"")
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)


class BodyLimitTest(_ServerCase):
    def test_oversized_content_length_is_rejected_before_reading_body(self):
        status, data, resp = self._post_headers_only(
            "/api/login", str(monitor_server.MAX_BODY_BYTES + 1))
        self.assertEqual(status, 413)
        self.assertEqual(data["error"], "request body too large")
        # 본문을 버리므로 HTTP/1.1 연결을 닫는다
        self.assertEqual(resp.getheader("Connection"), "close")

    def test_invalid_content_length_is_rejected_with_400(self):
        for value in ("abc", "-5", "12abc", "1.5"):
            with self.subTest(value=value):
                status, data, _ = self._post_headers_only("/api/login", value)
                self.assertEqual(status, 400)
                self.assertEqual(data["error"], "invalid Content-Length")

    def test_valid_body_within_limit_is_still_parsed(self):
        status, data, _ = self._request("POST", "/api/login", {"token": "wrong"})
        self.assertEqual(status, 401)
        self.assertEqual(data["error"], "unauthorized")
        padded = {"token": "wrong", "pad": "a" * 4096}
        status, data, _ = self._request("POST", "/api/login", padded)
        self.assertEqual(status, 401)

    def test_authenticated_route_still_enforces_body_limit(self):
        status, data, _ = self._post_headers_only(
            "/api/settings?t=" + TOKEN, str(monitor_server.MAX_BODY_BYTES + 1))
        self.assertEqual(status, 413)
        self.assertEqual(data["error"], "request body too large")


class AuthBeforeBodyTest(_ServerCase):
    PROTECTED_POST_ROUTES = (
        "/api/settings",
        "/api/theme",
        "/api/voice",
        "/api/start",
        "/api/stop",
        "/api/update",
        "/api/media-key",
        "/api/muse-send",
    )

    def test_unauthenticated_post_is_rejected_before_reading_body(self):
        huge = str(10 * 1024 * 1024 * 1024)  # 10 GiB: 읽으려 들면 응답이 오지 않는다
        for path in self.PROTECTED_POST_ROUTES:
            with self.subTest(path=path):
                status, data, _ = self._post_headers_only(path, huge)
                self.assertEqual(status, 401)
                self.assertEqual(data["error"], "unauthorized")

    def test_authenticated_post_still_reads_body(self):
        # 인증 검사를 본문 앞으로 옮긴 뒤에도 정상 요청 본문은 그대로 처리된다
        status, data, _ = self._request("POST", "/api/settings?t=" + TOKEN, {})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "no settings to update")
        status, data, _ = self._request("POST", "/api/theme?t=" + TOKEN, {"theme": "bogus"})
        self.assertEqual(status, 400)
        self.assertIn("unsupported tui.theme", data["error"])


class GetFailureLoggingTest(_ServerCase):
    def _get_failure(self, path, target, exc):
        logs = []

        def fake_log(level, msg, **fields):
            logs.append((level, msg, fields))

        with mock.patch.object(monitor_server.silent_log, "log", side_effect=fake_log), \
                mock.patch.object(target[0], target[1], side_effect=exc):
            status, data, _ = self._request("GET", path)
        return status, data, logs

    def test_get_routes_log_masked_error_and_keep_500_json(self):
        cases = (
            ("/api/repo-size", (monitor_server.tui_page, "repo_size_payload"), "repo size failed"),
            ("/api/resources", (monitor_server.tui_page, "sys_payload"), "resources failed"),
            ("/api/m11/list", (monitor_server.tui_page, "m11_payload"), "m11 list failed"),
            ("/api/m11/preview", (monitor_server.tui_page, "m11_preview_payload"),
             "m11 preview failed"),
            ("/api/m11/agents", (monitor_server.tui_page, "m11_agents_payload"),
             "m11 agents failed"),
            ("/api/settings", (monitor_server.core, "get_tui_settings"), "settings load failed"),
            ("/api/frame", (monitor_server.tui_page, "render"), "frame render failed"),
            ("/api/theme", (monitor_server.core, "get_tui_theme"), "theme load failed"),
            ("/api/voice", (monitor_server.core, "get_voice_status"), "voice status failed"),
            ("/api/status", (monitor_server, "build_status"), "status build failed"),
            ("/api/update-check?t=" + TOKEN, (monitor_server.core, "check_update"),
             "update check failed"),
        )
        for path, target, message in cases:
            with self.subTest(path=path):
                status, data, logs = self._get_failure(
                    path, target, RuntimeError("boom token=abc123"))
                self.assertEqual(status, 500)
                self.assertIn("error", data)
                records = [entry for entry in logs if entry[1] == message]
                self.assertEqual(len(records), 1, logs)
                level, _msg, fields = records[0]
                self.assertEqual(level, "error")
                self.assertIn("RuntimeError: boom token=***", fields.get("error", ""))
                self.assertNotIn("abc123", json.dumps(fields, ensure_ascii=False))

    def test_ultron_history_logs_unexpected_error_and_keeps_empty_entries(self):
        logs = []

        def fake_log(level, msg, **fields):
            logs.append((level, msg, fields))

        boom = RuntimeError("ultron boom token=abc123")
        with mock.patch.object(monitor_server.silent_log, "log", side_effect=fake_log), \
                mock.patch.object(monitor_server, "_service_port", return_value=1), \
                mock.patch("urllib.request.urlopen", side_effect=boom):
            status, data, _ = self._request("GET", "/api/ultron/history")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"entries": []})
        records = [entry for entry in logs if entry[1] == "ultron history failed"]
        self.assertEqual(len(records), 1, logs)
        self.assertEqual(records[0][0], "error")
        self.assertIn("RuntimeError: ultron boom token=***", records[0][2].get("error", ""))
        self.assertNotIn("abc123", json.dumps(records[0][2], ensure_ascii=False))

    def test_ultron_history_connection_refused_is_logged_as_unavailable(self):
        logs = []

        def fake_log(level, msg, **fields):
            logs.append((level, msg, fields))

        refused = urllib.error.URLError(ConnectionRefusedError("connection refused"))
        with mock.patch.object(monitor_server.silent_log, "log", side_effect=fake_log), \
                mock.patch.object(monitor_server, "_service_port", return_value=1), \
                mock.patch("urllib.request.urlopen", side_effect=refused):
            status, data, _ = self._request("GET", "/api/ultron/history")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"entries": []})
        records = [entry for entry in logs if entry[1] == "ultron history unavailable"]
        self.assertEqual(len(records), 1, logs)
        self.assertEqual(records[0][0], "debug")


if __name__ == "__main__":
    unittest.main()
