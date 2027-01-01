"""remote-mcp /health가 공통 5필드 기준을 지키고 기존 필드를 보존하는지 검증한다."""
import http.client
import importlib.util
import json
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

    def test_health_has_baseline_fields_and_keeps_existing_extras(self):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            conn.request("GET", "/health")
            resp = conn.getresponse()
            status = resp.status
            data = json.loads(resp.read().decode("utf-8"))
        finally:
            conn.close()
        self.assertEqual(status, 200)
        self.assertIs(data["ok"], True)
        self.assertEqual(data["service"], "remote-mcp")
        self.assertIsInstance(data["version"], str)
        self.assertTrue(data["version"])
        self.assertIsInstance(data["uptime_s"], int)
        self.assertGreaterEqual(data["uptime_s"], 0)
        self.assertEqual(data["degraded"], [])
        self.assertEqual(data["actions"], ["echo-ok"])
        self.assertIs(data["mcp"], True)
        self.assertEqual(mod.health_contract.validate_health_payload(data), [])


if __name__ == "__main__":
    unittest.main()
