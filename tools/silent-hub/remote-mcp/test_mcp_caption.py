"""remote-mcp MCP 클라이언트 캡션(라벨 해석·단계 기록·음성 보호·실패 격리) 테스트."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
TRAY_DIR = HERE.parent
for _path in (str(HERE), str(TRAY_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import core  # noqa: E402
import mcp_caption  # noqa: E402
from server import make_handler  # noqa: E402


class _Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


class ClientLabelResolutionTest(unittest.TestCase):
    def test_header_beats_client_info_registry_and_user_agent(self):
        registry = mcp_caption.ClientRegistry()
        registry.remember("s1", "PickLe")
        headers = {"X-Client-Name": "Muse", "User-Agent": "curl/8.5.0"}
        self.assertEqual(
            mcp_caption.resolve_client_label(headers, "s1", "장난", registry),
            "Muse",
        )

    def test_client_info_then_registry_then_user_agent_then_fallback(self):
        registry = mcp_caption.ClientRegistry()
        self.assertEqual(
            mcp_caption.resolve_client_label({"User-Agent": "pickle-mcp/1.2"}, "s1", "Peanut", registry),
            "Peanut",
        )
        self.assertEqual(
            mcp_caption.resolve_client_label({"User-Agent": "pickle-mcp/1.2"}, "s1", "", registry),
            "pickle-mcp",
        )
        registry.remember("s1", "Pickle")
        self.assertEqual(
            mcp_caption.resolve_client_label({"User-Agent": "pickle-mcp/1.2"}, "s1", "", registry),
            "Pickle",
        )
        self.assertEqual(mcp_caption.resolve_client_label({}, "s2", "", registry), "MCP client")

    def test_label_is_sanitized_and_clipped(self):
        raw = "  Pickle\n\t\x07 클라이언트 " + "가" * 60
        label = mcp_caption.sanitize_client_label(raw)
        self.assertNotIn("\n", label)
        self.assertNotIn("\x07", label)
        self.assertLessEqual(len(label), mcp_caption.CAPTION_CLIENT_MAX_CHARS)
        self.assertTrue(label.startswith("Pickle 클라이언트"))
        self.assertEqual(mcp_caption.sanitize_client_label(" \n\t\x00 "), "")

    def test_user_agent_token_drops_version_and_comment(self):
        self.assertEqual(
            mcp_caption.user_agent_label({"User-Agent": "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36"}),
            "Mozilla",
        )
        self.assertEqual(
            mcp_caption.user_agent_label({"User-Agent": "PickleAgent/2.0.1 (+https://example.invalid)"}),
            "PickleAgent",
        )
        self.assertEqual(mcp_caption.user_agent_label({"User-Agent": "///"}), "")

    def test_auth_header_is_never_used_as_label(self):
        secret = "super-secret-bearer-value-123"  # secret-ok: fake fixture value
        headers = {"Authorization": f"Bearer {secret}", "User-Agent": "Pickle/1.0"}
        label = mcp_caption.resolve_client_label(headers)
        self.assertEqual(label, "Pickle")
        self.assertNotIn(secret, label)

    def test_registry_is_bounded_and_forgets(self):
        registry = mcp_caption.ClientRegistry(max_sessions=2)
        registry.remember("a", "A")
        registry.remember("b", "B")
        registry.remember("c", "C")
        self.assertEqual(registry.lookup("a"), "")
        self.assertEqual(registry.lookup("c"), "C")
        registry.forget("c")
        self.assertEqual(registry.lookup("c"), "")


class McpCaptionWriteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tray = self.root / "tools" / "silent-hub"
        self.tray.mkdir(parents=True)
        self.state_path = self.root / "tmp" / "voice-caption.json"
        self.clock = _Clock(1000.0)
        self.spawns = []
        self.caption = mcp_caption.McpCaption(
            base_dir=self.tray, spawn_window=lambda: self.spawns.append(1), clock=self.clock
        )

    def _record(self):
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def test_connected_running_disconnected_use_shared_contract(self):
        self.caption.connected("Pickle")
        data = self._record()
        self.assertEqual(data["stage"], "mcp_connected")
        self.assertEqual(data["label"], "Pickle MCP 연결됨")
        # MCP 활성(연결·실행/요청 중)은 빨간 신호등(녹화등) 톤이다.
        self.assertEqual(data["tone"], core.CAPTION_TONE_RECORDING)
        self.assertAlmostEqual(data["expires_at"], 1015.0)
        self.assertEqual(len(self.spawns), 1)

        self.caption.running("Pickle", "pickle_chat_send")
        data = self._record()
        self.assertEqual(data["stage"], "mcp_running")
        self.assertEqual(data["label"], "Pickle MCP 실행 중 · pickle_chat_send")
        self.assertEqual(data["tone"], core.CAPTION_TONE_RECORDING)
        self.assertAlmostEqual(data["expires_at"], 1030.0)

        self.caption.disconnected("Pickle")
        data = self._record()
        self.assertEqual(data["stage"], "mcp_disconnected")
        self.assertEqual(data["label"], "Pickle MCP 연결 해제")
        self.assertEqual(data["tone"], core.CAPTION_TONE_NORMAL)
        self.assertAlmostEqual(data["expires_at"], 1005.0)
        self.assertEqual(len(self.spawns), 3)

    def test_empty_client_falls_back_and_tool_name_is_sanitized(self):
        self.caption.running("", "bad name\nwith\x07control")
        data = self._record()
        self.assertEqual(data["speaker"], "MCP client")
        self.assertIn("MCP 실행 중", data["label"])
        self.assertNotIn("\n", data["label"])
        self.assertNotIn("\x07", data["label"])
        self.assertLessEqual(len(data["label"]), core.CAPTION_MAX_CHARS)

    def test_sensitive_values_are_not_written(self):
        secret = "Bearer abcdef0123456789secret"  # secret-ok: fake fixture value
        self.caption.connected(secret)
        self.assertNotIn("abcdef0123456789secret", self.state_path.read_text(encoding="utf-8"))

    def test_disabled_caption_writes_nothing(self):
        caption = mcp_caption.McpCaption(enabled=False, base_dir=self.tray, spawn_window=lambda: self.spawns.append(1))
        self.assertIsNone(caption.connected("Pickle"))
        self.assertFalse(self.state_path.exists())
        self.assertEqual(self.spawns, [])

    def test_live_voice_caption_is_not_clobbered(self):
        core.write_voice_caption("recording", speaker="뮤즈", now=1000.0, base_dir=self.tray)
        self.clock.now = 1005.0
        self.assertIsNone(self.caption.connected("Pickle"))
        self.assertEqual(self._record()["label"], "뮤즈 녹음 중")
        self.assertEqual(self.spawns, [])

        core.write_voice_caption("speaking", speaker="뮤즈", text="답", now=1010.0, base_dir=self.tray)
        self.clock.now = 1011.0
        self.assertIsNone(self.caption.disconnected("Pickle"))
        self.assertEqual(self._record()["stage"], "speaking")

        # 음성 캡션이 만료되면 다시 MCP 캡션을 쓸 수 있다.
        self.clock.now = 1010.0 + core.CAPTION_TTL["speaking"] + 1
        self.assertIsNotNone(self.caption.disconnected("Pickle"))
        self.assertEqual(self._record()["stage"], "mcp_disconnected")

    def test_non_priority_stage_can_be_replaced(self):
        core.write_voice_caption("listening", speaker="뮤즈", now=1000.0, base_dir=self.tray)
        self.assertIsNotNone(self.caption.connected("Pickle"))
        self.assertEqual(self._record()["stage"], "mcp_connected")

    def test_caption_and_spawn_failures_do_not_raise(self):
        with mock.patch.object(core, "write_voice_caption", side_effect=OSError("disk full")):
            self.assertIsNone(self.caption.connected("Pickle"))
        with mock.patch.object(core, "read_voice_caption", side_effect=RuntimeError("boom")):
            self.assertIsNone(self.caption.connected("Pickle"))
        caption = mcp_caption.McpCaption(
            base_dir=self.tray, spawn_window=mock.Mock(side_effect=OSError("no powershell")), clock=self.clock
        )
        record = caption.connected("Pickle")
        self.assertIsNotNone(record)
        self.assertEqual(self._record()["stage"], "mcp_connected")


class McpServerCaptionIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.tray = Path(self.tmpdir.name) / "tools" / "silent-hub"
        self.tray.mkdir(parents=True)
        self.state_path = Path(self.tmpdir.name) / "tmp" / "voice-caption.json"
        self.token = "test-secret-token-456" # secret-ok: intentional fixture value
        self.spawns = []
        config = {
            "timeout_sec": 5,
            "max_output_bytes": 1024,
            "actions": {"echo-ok": {"cmd": [sys.executable, "-c", "print('hello')"]}},
        }
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(
                config,
                self.token,
                None,
                chat_state_path=Path(self.tmpdir.name) / "chat_session.json",
                caption_base_dir=self.tray,
                caption_spawn=lambda: self.spawns.append(1),
            ),
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def _request(self, method, path, body=None, token=None, headers=None):
        hdrs = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        if token is not None:
            hdrs["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, headers=hdrs, method=method
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, (json.loads(raw) if raw else None), resp.headers
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8")
            return err.code, (json.loads(raw) if raw else None), err.headers

    def _record(self):
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def test_initialize_shows_connected_with_client_info_name(self):
        code, _, headers = self._request(
            "POST",
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"clientInfo": {"name": "Pickle", "version": "1.0"}},
            },
            token=self.token,
            headers={"User-Agent": "python-urllib/3.12"},
        )
        self.assertEqual(code, 200)
        session_id = headers.get("Mcp-Session-Id")
        self.assertTrue(session_id)
        record = self._record()
        self.assertEqual(record["stage"], "mcp_connected")
        self.assertEqual(record["label"], "Pickle MCP 연결됨")
        self.assertEqual(len(self.spawns), 1)

    def test_x_client_name_header_beats_client_info(self):
        self._request(
            "POST",
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"clientInfo": {"name": "Ignored"}},
            },
            token=self.token,
            headers={"X-Client-Name": "Muse"},
        )
        self.assertEqual(self._record()["label"], "Muse MCP 연결됨")

    def test_tool_call_records_running_then_disconnected_without_leaking_token(self):
        _, _, init_headers = self._request(
            "POST",
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"clientInfo": {"name": "Pickle"}},
            },
            token=self.token,
        )
        session_id = init_headers.get("Mcp-Session-Id")
        code, data, _ = self._request(
            "POST",
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "pickle_chat_read", "arguments": {"session_id": "no-such"}},
            },
            token=self.token,
            headers={"Mcp-Session-Id": session_id},
        )
        self.assertEqual(code, 200)
        self.assertTrue(data["result"]["isError"])
        record = self._record()
        self.assertEqual(record["stage"], "mcp_disconnected")
        # 세션 캐시(clientInfo.name)로 클라이언트 라벨이 유지된다.
        self.assertEqual(record["label"], "Pickle MCP 연결 해제")
        self.assertNotIn(self.token, self.state_path.read_text(encoding="utf-8"))

        code, _, _ = self._request(
            "POST",
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "echo_ok", "arguments": {}},
            },
            token=self.token,
            headers={"Mcp-Session-Id": session_id},
        )
        self.assertEqual(code, 200)
        self.assertEqual(self._record()["stage"], "mcp_disconnected")

    def test_delete_session_shows_disconnected(self):
        _, _, init_headers = self._request(
            "POST",
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"clientInfo": {"name": "Pickle"}},
            },
            token=self.token,
        )
        session_id = init_headers.get("Mcp-Session-Id")
        code, _, _ = self._request(
            "DELETE",
            "/mcp",
            token=self.token,
            headers={"Mcp-Session-Id": session_id},
        )
        self.assertEqual(code, 204)
        record = self._record()
        self.assertEqual(record["stage"], "mcp_disconnected")
        self.assertEqual(record["label"], "Pickle MCP 연결 해제")
        self.assertAlmostEqual(record["ttl"], 5.0, delta=1.0)

    def test_caption_failure_never_breaks_mcp_response(self):
        with mock.patch.object(core, "write_voice_caption", side_effect=OSError("caption down")):
            code, data, _ = self._request(
                "POST",
                "/mcp",
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"clientInfo": {"name": "Pickle"}},
                },
                token=self.token,
            )
        self.assertEqual(code, 200)
        self.assertIn("serverInfo", data["result"])

    def test_voice_recording_caption_is_preserved_during_mcp_call(self):
        core.write_voice_caption("recording", speaker="뮤즈", base_dir=self.tray)
        code, _, _ = self._request(
            "POST",
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"clientInfo": {"name": "Pickle"}},
            },
            token=self.token,
        )
        self.assertEqual(code, 200)
        self.assertEqual(self._record()["label"], "뮤즈 녹음 중")


if __name__ == "__main__":
    unittest.main()
