import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from server import _decode_subprocess_output, make_handler
from http.server import ThreadingHTTPServer


class RemoteBridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.audit_path = Path(self.tmpdir.name) / "audit.jsonl"
        self.token = "test-secret-token-123" # secret-ok: intentional, tracked in improvement item 1.1
        config = {
            "timeout_sec": 5,
            "max_output_bytes": 1024,
            "actions": {
                "echo-ok": {"cmd": [sys.executable, "-c", "print('hello-bridge')"]},
                "utf8-ok": {
                    "cmd": [
                        sys.executable,
                        "-c",
                        "import sys; sys.stdout.buffer.write('{\"text\": \"안녕하세요\"}'.encode('utf-8'))",
                    ]
                },
            },
        }
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(
                config,
                self.token,
                self.audit_path,
                chat_state_path=Path(self.tmpdir.name) / "chat_session.json",
                caption_base_dir=Path(self.tmpdir.name) / "tray",
                caption_spawn=lambda: None,
            ),
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def _request(self, method: str, path: str, body: dict | None = None, token: str | None = None):
        headers = {}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_health_needs_no_auth_and_lists_actions(self) -> None:
        code, data = self._request("GET", "/health")
        self.assertEqual(code, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["service"], "remote-mcp")
        self.assertIsInstance(data["version"], str)
        self.assertIsInstance(data["uptime_s"], int)
        self.assertEqual(data["degraded"], [])
        self.assertEqual(data["actions"], ["echo-ok", "utf8-ok"])

    def test_run_requires_valid_bearer_token(self) -> None:
        code, data = self._request("POST", "/run", {"action": "echo-ok"})
        self.assertEqual(code, 401)
        self.assertEqual(data["error"], "unauthorized")

        code2, _ = self._request("POST", "/run", {"action": "echo-ok"}, token="wrong")
        self.assertEqual(code2, 401)

    def test_run_blocks_unlisted_action(self) -> None:
        code, data = self._request(
            "POST",
            "/run",
            {"action": "rm -rf /"},
            token=self.token,
        )
        self.assertEqual(code, 403)
        self.assertEqual(data["error"], "action_not_allowed")

    def test_run_executes_allowlisted_action_and_audits(self) -> None:
        code, data = self._request(
            "POST",
            "/run",
            {"action": "echo-ok"},
            token=self.token,
        )
        self.assertEqual(code, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["exit_code"], 0)
        self.assertIn("hello-bridge", data["stdout"])
        self.assertTrue(self.audit_path.exists())
        lines = self.audit_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)


    def test_decode_subprocess_output_uses_utf8(self) -> None:
        self.assertEqual(_decode_subprocess_output("{\"text\": \"안녕하세요\"}".encode("utf-8")), "{\"text\": \"안녕하세요\"}")
        self.assertEqual(_decode_subprocess_output(b""), "")
        self.assertEqual(_decode_subprocess_output(None), "")
        self.assertIn("\ufffd", _decode_subprocess_output(b"\xff\xfe"))

    def test_run_decodes_utf8_action_output(self) -> None:
        code, data = self._request(
            "POST",
            "/run",
            {"action": "utf8-ok"},
            token=self.token,
        )
        self.assertEqual(code, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["stdout"].strip(), '{"text": "안녕하세요"}')

    def test_mcp_lists_chat_tools_and_rejects_unknown_session(self) -> None:
        code, data = self._request(
            "POST",
            "/mcp",
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            token=self.token,
        )
        self.assertEqual(code, 200)
        names = [tool["name"] for tool in data["result"]["tools"]]
        for name in (
            "pickle_chat_open",
            "pickle_chat_send",
            "pickle_chat_read",
            "pickle_chat_close",
        ):
            self.assertIn(name, names)

        code2, data2 = self._request(
            "POST",
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "pickle_chat_read",
                    "arguments": {"session_id": "no-such-session"},
                },
            },
            token=self.token,
        )
        self.assertEqual(code2, 200)
        self.assertTrue(data2["result"]["isError"])
        self.assertEqual(data2["result"]["structuredContent"]["error"], "session_not_found")

if __name__ == "__main__":
    unittest.main()
