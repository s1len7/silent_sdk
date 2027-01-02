"""remote-mcp MCP 클라이언트 캡션(라벨 해석·단계 기록·음성 보호·실패 격리) 테스트."""
import json
import sys
import tempfile
import threading
import time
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
                caption_spawn=lambda: self.spawns.append(self._record()["label"]),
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
        self.assertRegex(record["label"], r"^Pickle MCP 연결됨 · 로컬 127\.0\.0\.1 · \d+s$")
        self.assertLessEqual(len(record["label"]), core.CAPTION_MAX_CHARS)
        self.assertEqual(record["meta"]["source"], "로컬 127.0.0.1")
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
        self.assertTrue(self._record()["label"].startswith("Muse MCP 연결됨 · 로컬 127.0.0.1 · "))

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
        # 세션 캐시(clientInfo.name)로 클라이언트 라벨이 유지되고 세션 경과 시간이 붙는다.
        self.assertRegex(record["label"], r"^Pickle MCP 연결 해제 · 로컬 127\.0\.0\.1 · \d+s$")
        running_labels = [label for label in self.spawns if "MCP 실행 중" in label]
        self.assertTrue(running_labels)
        self.assertRegex(
            running_labels[0],
            r"^Pickle MCP 실행 중 · pickle_chat_read · 로컬 127\.0\.0\.1 · \d+s$",
        )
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
        self.assertRegex(record["label"], r"^Pickle MCP 연결 해제 · 로컬 127\.0\.0\.1 · \d+s$")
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

    def test_forwarded_header_from_trusted_loopback_peer_shows_masked_remote_ip(self):
        self._request(
            "POST",
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"clientInfo": {"name": "Pickle"}},
            },
            token=self.token,
            headers={"X-Forwarded-For": "203.0.113.9, 10.0.0.1"},
        )
        record = self._record()
        self.assertIn("원격 203.0.*.*", record["label"])
        self.assertNotIn("203.0.113.9", self.state_path.read_text(encoding="utf-8"))

    def test_x_real_ip_header_used_when_no_forwarded_for(self):
        self._request(
            "POST",
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"clientInfo": {"name": "Pickle"}},
            },
            token=self.token,
            headers={"X-Real-IP": "100.64.10.5"},  # secret-ok: CGNAT range test fixture
        )
        self.assertIn("TS 100.64.*.*", self._record()["label"])

    def test_delete_without_initialize_omits_unknown_elapsed(self):
        code, _, _ = self._request(
            "DELETE",
            "/mcp",
            token=self.token,
            headers={"X-Client-Name": "Pickle", "Mcp-Session-Id": "unknown-session"},
        )
        self.assertEqual(code, 204)
        record = self._record()
        self.assertEqual(record["label"], "Pickle MCP 연결 해제 · 로컬 127.0.0.1")


class CaptionSourceTest(unittest.TestCase):
    def test_loopback_peer_without_headers_is_local(self):
        self.assertEqual(mcp_caption.caption_source({}, "127.0.0.1"), "로컬 127.0.0.1")
        self.assertEqual(mcp_caption.caption_source({}, "::1"), "로컬 ::1")

    def test_trusted_forwarded_headers_are_used_in_order(self):
        headers = {"X-Forwarded-For": "203.0.113.9, 10.0.0.1", "X-Real-IP": "100.64.10.5"}  # secret-ok: CGNAT range test fixture
        self.assertEqual(mcp_caption.caption_source(headers, "127.0.0.1"), "원격 203.0.*.*")
        self.assertEqual(
            mcp_caption.caption_source({"X-Real-IP": "100.64.10.5"}, "127.0.0.1"),  # secret-ok: CGNAT range test fixture
            "TS 100.64.*.*",
        )
        # 사설 LAN 프록시 peer도 전달 헤더를 신뢰한다.
        self.assertEqual(
            mcp_caption.caption_source({"X-Forwarded-For": "192.168.0.25"}, "192.168.0.10"),
            "LAN 192.168.*.*",
        )

    def test_public_or_tailscale_peer_cannot_spoof_forwarded_headers(self):
        spoofed = {"X-Forwarded-For": "127.0.0.1", "X-Real-IP": "127.0.0.1"}
        self.assertEqual(mcp_caption.caption_source(spoofed, "203.0.113.50"), "원격 203.0.*.*")
        self.assertEqual(mcp_caption.caption_source(spoofed, "100.100.1.2"), "TS 100.100.*.*")  # secret-ok: CGNAT range test fixture

    def test_ip_classification_ranges_and_masking(self):
        cases = {
            "127.0.0.1": "로컬 127.0.0.1",
            "100.64.0.5": "TS 100.64.*.*",  # secret-ok: CGNAT range test fixture
            "100.100.1.2": "TS 100.100.*.*",  # secret-ok: CGNAT range test fixture
            "10.0.0.5": "LAN 10.0.*.*",
            "172.16.5.4": "LAN 172.16.*.*",
            "169.254.1.9": "LAN 169.254.*.*",
            "192.0.2.10": "원격 192.0.*.*",
            "fd7a:115c:a1e0::1": "TS fd7a:115c:*",
            "::ffff:127.0.0.1": "로컬 127.0.0.1",
            "not-an-ip": "",
            "": "",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(mcp_caption.classify_ip(raw), expected)

    def test_forwarded_headers_with_invalid_values_fall_back_to_peer(self):
        self.assertEqual(mcp_caption.resolve_client_ip({"X-Forwarded-For": "bad"}, "127.0.0.1"), "127.0.0.1")
        self.assertEqual(mcp_caption.resolve_client_ip({}, ""), "")

    def test_caption_info_omits_missing_values_and_formats_elapsed(self):
        self.assertEqual(mcp_caption.caption_info("", None, 1000.0), "")
        self.assertEqual(mcp_caption.caption_info("로컬 127.0.0.1", None, 1000.0), "로컬 127.0.0.1")
        self.assertEqual(mcp_caption.caption_info("", 1000.0, 1012.0), "12s")
        self.assertEqual(mcp_caption.caption_info("TS 100.64.*.*", 1000.0, 1200.0), "TS 100.64.*.* · 3m 20s")
        self.assertEqual(mcp_caption.caption_info("", 1000.0, 4900.0), "1h 05m")
        self.assertEqual(mcp_caption.caption_info("", "bad", 1000.0), "")

    def test_format_caption_elapsed_examples(self):
        self.assertEqual(core.format_caption_elapsed(0), "0s")
        self.assertEqual(core.format_caption_elapsed(12.9), "12s")
        self.assertEqual(core.format_caption_elapsed(60), "1m 00s")
        self.assertEqual(core.format_caption_elapsed(200), "3m 20s")
        self.assertEqual(core.format_caption_elapsed(3600), "1h 00m")
        self.assertEqual(core.format_caption_elapsed(3900), "1h 05m")
        self.assertEqual(core.format_caption_elapsed(-5), "0s")
        self.assertEqual(core.format_caption_elapsed("bad"), "")

    def test_format_caption_with_info_keeps_contract(self):
        label = core.format_caption("mcp_running", speaker="Pickle", text="pickle_chat_send",
                                    info="TS 100.64.*.* · 3m 20s")
        self.assertEqual(label, "Pickle MCP 실행 중 · pickle_chat_send · TS 100.64.*.* · 3m 20s")
        self.assertLessEqual(len(label), core.CAPTION_MAX_CHARS)
        self.assertEqual(core.format_caption("mcp_connected", speaker="Pickle", info="로컬 127.0.0.1 · 12s"),
                         "Pickle MCP 연결됨 · 로컬 127.0.0.1 · 12s")


class CaptionElapsedRefreshTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tray = self.root / "tools" / "silent-hub"
        self.tray.mkdir(parents=True)
        self.state_path = self.root / "tmp" / "voice-caption.json"
        self.clock = _Clock(1000.0)
        self.caption = mcp_caption.McpCaption(
            base_dir=self.tray, spawn_window=lambda: None, clock=self.clock, ticker=False
        )

    def _record(self):
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def test_registry_keeps_connection_time_until_forgotten(self):
        registry = mcp_caption.ClientRegistry()
        self.assertIsNone(registry.connected_since("s1"))
        registry.remember("s1", "Pickle", connected_at=1000.0, source="로컬 127.0.0.1")
        registry.remember("s1", "Pickle", connected_at=1500.0, source="로컬 127.0.0.1")
        self.assertEqual(registry.connected_since("s1"), 1000.0)
        self.assertEqual(registry.session_info("s1")["source"], "로컬 127.0.0.1")
        registry.forget("s1")
        self.assertIsNone(registry.connected_since("s1"))

    def test_refresh_updates_elapsed_but_keeps_expiry_and_ttl(self):
        record = self.caption.connected("Pickle", source="로컬 127.0.0.1", since=1000.0)
        self.assertEqual(record["label"], "Pickle MCP 연결됨 · 로컬 127.0.0.1 · 0s")
        self.assertAlmostEqual(record["expires_at"], 1015.0)
        self.clock.now = 1003.4
        updated = self.caption._refresh_record(record)
        self.assertIsNotNone(updated)
        self.assertEqual(updated["label"], "Pickle MCP 연결됨 · 로컬 127.0.0.1 · 3s")
        self.assertAlmostEqual(updated["expires_at"], 1015.0)
        self.assertAlmostEqual(updated["ttl"], 15.0)
        self.assertEqual(self._record()["label"], updated["label"])

    def test_running_caption_shows_session_elapsed(self):
        self.clock.now = 1200.0
        record = self.caption.running("Pickle", "pickle_chat_send", source="TS 100.64.*.*", since=1000.0)
        self.assertEqual(record["label"], "Pickle MCP 실행 중 · pickle_chat_send · TS 100.64.*.* · 3m 20s")
        self.assertLessEqual(len(record["label"]), core.CAPTION_MAX_CHARS)
        self.clock.now = 1215.0
        updated = self.caption._refresh_record(record)
        self.assertEqual(updated["label"], "Pickle MCP 실행 중 · pickle_chat_send · TS 100.64.*.* · 3m 35s")

    def test_refresh_stops_at_expiry_or_when_another_caption_replaces_it(self):
        record = self.caption.connected("Pickle", source="로컬 127.0.0.1", since=1000.0)
        self.clock.now = 1015.0
        self.assertIsNone(self.caption._refresh_record(record))
        self.clock.now = 1002.0
        record = self.caption.connected("Pickle", source="로컬 127.0.0.1", since=1000.0)
        core.write_voice_caption("listening", speaker="뮤즈", now=1002.0, base_dir=self.tray)
        self.assertIsNone(self.caption._refresh_record(record))
        self.assertEqual(self._record()["label"], "뮤즈 듣는 중")

    def test_refresh_stops_when_voice_recording_becomes_active(self):
        record = self.caption.connected("Pickle", source="로컬 127.0.0.1", since=1000.0)
        self.clock.now = 1002.0
        core.write_voice_caption("recording", speaker="뮤즈", now=1002.0, base_dir=self.tray)
        self.assertIsNone(self.caption._refresh_record(record))
        self.assertEqual(self._record()["label"], "뮤즈 녹음 중")

    def test_disconnected_keeps_final_session_duration_without_ticking(self):
        record = self.caption.disconnected("Pickle", source="로컬 127.0.0.1", since=1000.0)
        self.clock.now = 1230.0
        record = self.caption.disconnected("Pickle", source="로컬 127.0.0.1", since=1000.0)
        self.assertEqual(record["label"], "Pickle MCP 연결 해제 · 로컬 127.0.0.1 · 3m 50s")
        self.assertEqual(self._record()["stage"], "mcp_disconnected")

    def test_ticker_thread_refreshes_live_elapsed(self):
        started = time.time()
        caption = mcp_caption.McpCaption(
            base_dir=self.tray, spawn_window=lambda: None, clock=time.time, ticker=True, tick_interval=0.05
        )
        record = caption.connected("Pickle", source="로컬 127.0.0.1", since=started)
        initial_updated = record["updated_at"]
        deadline = time.time() + 2.0
        changed = False
        while time.time() < deadline:
            data = self._record()
            if data["updated_at"] > initial_updated and data["label"].endswith("s"):
                changed = True
                break
            time.sleep(0.02)
        caption._set_tick(None)
        self.assertTrue(changed)


class McpSessionEventContractTest(unittest.TestCase):
    """연결·해제 전환만 단조 증가 seq 이벤트로 남기고 경과 틱·도구 실행은 조용한지."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tray = self.root / "tools" / "silent-hub"
        self.tray.mkdir(parents=True)
        self.event_path = self.root / "tmp" / "mcp-session-event.json"
        self.state_path = self.root / "tmp" / "voice-caption.json"
        self.clock = _Clock(1000.0)
        self.caption = mcp_caption.McpCaption(
            base_dir=self.tray, spawn_window=lambda: None, clock=self.clock, ticker=False
        )

    def _event(self):
        return json.loads(self.event_path.read_text(encoding="utf-8"))

    def test_connected_emits_one_masked_event_and_running_or_tick_does_not(self):
        self.caption.connected("Pickle", source="로컬 127.0.0.1", since=1000.0)
        event = self._event()
        self.assertEqual(event["seq"], 1)
        self.assertEqual(event["kind"], "connected")
        self.assertEqual(event["text"], "Pickle MCP 연결됨 · 로컬 127.0.0.1 · 0s")
        self.clock.now = 1005.0
        self.caption.running("Pickle", "pickle_chat_send", source="로컬 127.0.0.1", since=1000.0)
        record = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.caption._refresh_record(record)
        self.assertEqual(self._event()["seq"], 1)
        # tools/call 종료 캡션(notify=False 기본)은 해제 알림을 만들지 않는다.
        self.caption.disconnected("Pickle", source="로컬 127.0.0.1", since=1000.0)
        self.assertEqual(self._event()["seq"], 1)

    def test_disconnected_with_notify_gets_next_seq_and_keeps_transition_text(self):
        source = mcp_caption.caption_source({"X-Real-IP": "100.64.1.2"}, "127.0.0.1")  # secret-ok: CGNAT range fixture
        self.assertEqual(source, "TS 100.64.*.*")
        self.caption.connected("Pickle", source=source, since=1000.0)
        self.clock.now = 1200.0
        self.caption.disconnected("Pickle", source=source, since=1000.0, notify=True)
        event = self._event()
        self.assertEqual(event["seq"], 2)
        self.assertEqual(event["kind"], "disconnected")
        self.assertEqual(event["text"], "Pickle MCP 연결 해제 · TS 100.64.*.* · 3m 20s")
        self.assertNotIn("100.64.1.2", self.event_path.read_text(encoding="utf-8"))  # secret-ok: CGNAT range fixture

    def test_seq_continues_after_caption_overwrites_and_new_process_instance(self):
        self.caption.connected("Pickle")
        core.write_voice_caption("listening", speaker="뮤즈", now=1001.0, base_dir=self.tray)
        self.assertEqual(self._event()["seq"], 1)
        fresh = mcp_caption.McpCaption(
            base_dir=self.tray, spawn_window=lambda: None, clock=self.clock, ticker=False
        )
        fresh.connected("Pickle")
        self.assertEqual(self._event()["seq"], 2)

    def test_event_failure_never_breaks_caption_write(self):
        with mock.patch.object(core, "write_mcp_session_event", side_effect=OSError("disk full")):
            record = self.caption.connected("Pickle")
        self.assertIsNotNone(record)
        self.assertEqual(json.loads(self.state_path.read_text(encoding="utf-8"))["stage"], "mcp_connected")
        self.assertFalse(self.event_path.exists())

    def test_voice_priority_skips_caption_but_still_emits_connect_event(self):
        core.write_voice_caption("recording", speaker="뮤즈", now=1000.0, base_dir=self.tray)
        self.assertIsNone(self.caption.connected("Pickle"))
        self.assertEqual(json.loads(self.state_path.read_text(encoding="utf-8"))["stage"], "recording")
        self.assertEqual(self._event()["kind"], "connected")

    def test_disabled_caption_writes_no_event(self):
        caption = mcp_caption.McpCaption(enabled=False, base_dir=self.tray, spawn_window=lambda: None)
        self.assertIsNone(caption.connected("Pickle"))
        self.assertFalse(self.event_path.exists())

    def test_event_never_contains_token(self):
        secret = "Bearer abcdef0123456789secret"  # secret-ok: fake fixture value
        self.caption.connected(secret)
        self.assertNotIn("abcdef0123456789secret", self.event_path.read_text(encoding="utf-8"))


class McpServerSessionEventIntegrationTest(unittest.TestCase):
    """서버 경로: 새 initialize와 알려진 세션 DELETE만 이벤트를 남기고 tools/call은 남기지 않는다."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.tray = Path(self.tmpdir.name) / "tools" / "silent-hub"
        self.tray.mkdir(parents=True)
        self.event_path = Path(self.tmpdir.name) / "tmp" / "mcp-session-event.json"
        self.token = "test-secret-token-789"  # secret-ok: intentional fixture value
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
                caption_spawn=lambda: None,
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

    def _event(self):
        return json.loads(self.event_path.read_text(encoding="utf-8"))

    def _initialize(self, headers=None):
        return self._request(
            "POST",
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"clientInfo": {"name": "Pickle"}},
            },
            token=self.token,
            headers=headers,
        )

    def test_initialize_emits_connected_once_and_tool_calls_stay_quiet(self):
        code, _, headers = self._initialize()
        self.assertEqual(code, 200)
        session_id = headers.get("Mcp-Session-Id")
        event = self._event()
        self.assertEqual(event["seq"], 1)
        self.assertEqual(event["kind"], "connected")
        self.assertRegex(event["text"], r"^Pickle MCP 연결됨 · 로컬 127\.0\.0\.1 · \d+s$")
        self.assertLessEqual(len(event["text"]), core.CAPTION_MAX_CHARS)
        for _ in range(2):
            code, _, _ = self._request(
                "POST",
                "/mcp",
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "echo_ok", "arguments": {}},
                },
                token=self.token,
                headers={"Mcp-Session-Id": session_id},
            )
            self.assertEqual(code, 200)
        self.assertEqual(self._event(), event)
        self.assertNotIn(self.token, self.event_path.read_text(encoding="utf-8"))

    def test_delete_known_session_emits_disconnected_once_and_other_deletes_are_quiet(self):
        _, _, headers = self._initialize()
        session_id = headers.get("Mcp-Session-Id")
        code, _, _ = self._request(
            "DELETE", "/mcp", token=self.token, headers={"Mcp-Session-Id": session_id}
        )
        self.assertEqual(code, 204)
        event = self._event()
        self.assertEqual(event["seq"], 2)
        self.assertEqual(event["kind"], "disconnected")
        self.assertRegex(event["text"], r"^Pickle MCP 연결 해제 · 로컬 127\.0\.0\.1 · \d+s$")
        # 같은 세션 반복 DELETE와 초기화한 적 없는 세션 DELETE는 다시 울리지 않는다.
        self._request("DELETE", "/mcp", token=self.token, headers={"Mcp-Session-Id": session_id})
        self._request("DELETE", "/mcp", token=self.token, headers={"Mcp-Session-Id": "unknown-session"})
        self.assertEqual(self._event(), event)

    def test_repeated_initialize_with_same_session_id_does_not_repeat_event(self):
        headers = {"Mcp-Session-Id": "fixed-session-id"}
        self._initialize(headers)
        self._initialize(headers)
        self.assertEqual(self._event()["seq"], 1)

    def test_unauthenticated_delete_emits_no_event(self):
        _, _, headers = self._initialize()
        session_id = headers.get("Mcp-Session-Id")
        code, _, _ = self._request(
            "DELETE", "/mcp", headers={"Mcp-Session-Id": session_id}
        )
        self.assertEqual(code, 204)
        self.assertEqual(self._event()["seq"], 1)
        self.assertEqual(self._event()["kind"], "connected")


if __name__ == "__main__":
    unittest.main()
