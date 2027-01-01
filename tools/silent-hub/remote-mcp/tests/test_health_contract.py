"""remote-mcp /health가 공통 5필드 기준을 지키고 기존 필드를 보존하는지 검증한다."""
import http.client
import importlib.util
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

SERVER_PATH = Path(__file__).resolve().parents[1] / "server.py"
SPEC = importlib.util.spec_from_file_location("remote_mcp_server_health", SERVER_PATH)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)

TOKEN = "test-health-token"  # secret-ok


class RemoteMcpHealthContractTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        config = {
            "timeout_sec": 5,
            "max_output_bytes": 1024,
            "actions": {"echo-ok": {"cmd": [sys.executable, "-c", "print('ok')"]}},
        }
        handler = mod.make_handler(
            config,
            TOKEN,
            self.dir / "audit.jsonl",
            chat_state_path=self.dir / "chat_session.json",
            caption_base_dir=self.dir / "tray",
            caption_spawn=lambda: None,
        )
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

    def _get(self, path: str, *, headers: dict | None = None) -> tuple[int, dict, bytes, dict]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            conn.request("GET", path, headers=headers or {})
            resp = conn.getresponse()
            raw = resp.read()
            return resp.status, json.loads(raw.decode("utf-8")), raw, {
                k.lower(): v for k, v in resp.getheaders()
            }
        finally:
            conn.close()

    def test_health_has_baseline_fields_and_keeps_existing_extras(self):
        status, data, _raw, headers = self._get("/health")
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers.get("content-type", ""))
        self.assertEqual(set(mod.health_contract.BASELINE_FIELDS),
                         {"ok", "service", "version", "uptime_s", "degraded"})
        self.assertIs(data["ok"], True)
        self.assertEqual(data["service"], mod.SERVICE_NAME)
        self.assertEqual(data["service"], "remote-mcp")
        self.assertIsInstance(data["version"], str)
        self.assertEqual(data["version"], mod.SERVICE_VERSION)
        self.assertTrue(data["version"])
        self.assertIsInstance(data["uptime_s"], int)
        self.assertNotIsInstance(data["uptime_s"], bool)
        self.assertGreaterEqual(data["uptime_s"], 0)
        self.assertEqual(data["degraded"], [])
        self.assertEqual(data["actions"], ["echo-ok"])
        self.assertIs(data["mcp"], True)
        self.assertEqual(mod.health_contract.validate_health_payload(data), [])

    def test_health_needs_no_auth_and_ignores_query_string(self):
        status, data, raw, _ = self._get("/health?compact=1&group=muse&t=ignored")
        self.assertEqual(status, 200)
        self.assertEqual(mod.health_contract.validate_health_payload(data), [])
        self.assertEqual(data["actions"], ["echo-ok"])
        self.assertIs(data["mcp"], True)
        self.assertGreater(len(raw), 0)

    def test_unknown_get_routes_return_404_json(self):
        for path in ("/", "/health/", "/health/extra", "/api/status"):
            with self.subTest(path=path):
                status, data, _raw, _headers = self._get(path)
                self.assertEqual(status, 404)
                self.assertEqual(data, {"ok": False, "error": "not_found"})

    def test_health_reflects_reloaded_actions_sorted(self):
        cfg_path = self.dir / "config.json"
        cfg_path.write_text(json.dumps({
            "timeout_sec": 5,
            "max_output_bytes": 1024,
            "actions": {"zeta": {"cmd": [sys.executable, "-c", "print('z')"]}},
        }), encoding="utf-8")
        handler = mod.make_handler(
            mod.load_config(cfg_path), TOKEN, self.dir / "audit-reload.jsonl",
            config_path=cfg_path,
            chat_state_path=self.dir / "chat-reload.json",
            caption_base_dir=self.dir / "tray",
            caption_spawn=lambda: None,
        )
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            host, port = httpd.server_address[:2]

            def get_health():
                conn = http.client.HTTPConnection(host, port, timeout=5)
                try:
                    conn.request("GET", "/health")
                    resp = conn.getresponse()
                    return resp.status, json.loads(resp.read().decode("utf-8"))
                finally:
                    conn.close()

            status, data = get_health()
            self.assertEqual(status, 200)
            self.assertEqual(data["actions"], ["zeta"])
            cfg_path.write_text(json.dumps({
                "timeout_sec": 5,
                "max_output_bytes": 1024,
                "actions": {
                    "zeta": {"cmd": [sys.executable, "-c", "print('z')"]},
                    "alpha": {"cmd": [sys.executable, "-c", "print('a')"]},
                },
            }), encoding="utf-8")
            stamp = cfg_path.stat().st_mtime + 10
            os.utime(cfg_path, (stamp, stamp))
            status, data = get_health()
            self.assertEqual(status, 200)
            self.assertEqual(data["actions"], ["alpha", "zeta"])
            self.assertEqual(mod.health_contract.validate_health_payload(data), [])
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
