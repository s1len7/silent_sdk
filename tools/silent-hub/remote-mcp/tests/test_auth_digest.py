"""remote-mcp Bearer 토큰 비교 회귀 테스트: 비ASCII 토큰도 TypeError 없이 401로 거절된다."""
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
SPEC = importlib.util.spec_from_file_location("remote_mcp_server_auth_digest", SERVER_PATH)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)

TOKEN = "test-auth-digest-token"  # secret-ok
NON_ASCII = "caf\u00e9"  # café


class RemoteMcpAuthDigestTest(unittest.TestCase):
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
            config, TOKEN, self.dir / "audit.jsonl",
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

    def _post_run(self, token):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            body = json.dumps({"action": "echo-ok"}).encode("utf-8")
            conn.request("POST", "/run", body=body,
                         headers={"Content-Type": "application/json",
                                  "Authorization": "Bearer " + token})
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read().decode("utf-8"))
        finally:
            conn.close()

    def test_secure_equals_handles_non_ascii(self):
        self.assertTrue(mod._secure_equals(TOKEN, TOKEN))
        self.assertFalse(mod._secure_equals(NON_ASCII, TOKEN))
        self.assertFalse(mod._secure_equals(None, TOKEN))

    def test_non_ascii_bearer_token_is_unauthorized(self):
        status, data = self._post_run(NON_ASCII)
        self.assertEqual(status, 401)
        self.assertEqual(data["error"], "unauthorized")

    def test_ascii_bearer_token_still_authorizes(self):
        status, data = self._post_run(TOKEN)
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])


if __name__ == "__main__":
    unittest.main()
