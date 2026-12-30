# agent-bridge 채팅 공통 헬퍼(core.py)와 monitor-server/tui 연결 검사.
import importlib.util
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import tui  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "monitor_server_agent_chat", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-agent-chat-token"  # secret-ok


class _BridgeDirCase(unittest.TestCase):
    """base_dir/tools/silent-tray/agent-bridge 아래 설정 파일을 임시 폴더에 만든다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name) / "tools" / "silent-tray"
        self.bridge = self.base / "agent-bridge"
        self.bridge.mkdir(parents=True)
        env_patcher = mock.patch.dict(os.environ, {}, clear=False)
        env_patcher.start()
        self.addCleanup(env_patcher.stop)
        os.environ.pop("AGENT_BRIDGE_TOKEN", None)

    def write_config(self, data):
        (self.bridge / "config.json").write_text(json.dumps(data), encoding="utf-8")

    def write_secrets(self, data):
        (self.bridge / "secrets.local.json").write_text(json.dumps(data), encoding="utf-8")


class AgentBridgeTargetTest(_BridgeDirCase):
    def test_env_token_wins_over_secrets_and_config(self):
        self.write_config({"port": 14675, "token": "from-config"})
        self.write_secrets({"token": "from-secrets"})
        os.environ["AGENT_BRIDGE_TOKEN"] = "from-env"
        url, token, model = core.load_agent_bridge_target(base_dir=str(self.base))
        self.assertEqual(url, "http://127.0.0.1:14675/v1/chat/completions")
        self.assertEqual(token, "from-env")
        self.assertEqual(model, core.DEFAULT_AGENT_CHAT_MODEL)

    def test_secrets_token_wins_over_config(self):
        self.write_config({"port": 14675, "token": "from-config"})
        self.write_secrets({"token": "from-secrets"})
        _, token, _ = core.load_agent_bridge_target(base_dir=str(self.base))
        self.assertEqual(token, "from-secrets")

    def test_config_token_used_when_no_env_or_secrets(self):
        self.write_config({"port": 14676, "token": "from-config"})
        url, token, model = core.load_agent_bridge_target(base_dir=str(self.base))
        self.assertEqual(url, "http://127.0.0.1:14676/v1/chat/completions")
        self.assertEqual(token, "from-config")
        self.assertEqual(model, "agent-bridge.local/junie-lite")

    def test_blank_secrets_token_falls_back_to_config(self):
        self.write_config({"port": 14675, "token": "from-config"})
        self.write_secrets({"token": "   "})
        _, token, _ = core.load_agent_bridge_target(base_dir=str(self.base))
        self.assertEqual(token, "from-config")

    def test_default_model_from_config_overrides_constant(self):
        self.write_config({"port": 14675, "token": "cfg", "default_model": "agent-bridge.local/kilo"})
        _, _, model = core.load_agent_bridge_target(base_dir=str(self.base))
        self.assertEqual(model, "agent-bridge.local/kilo")

    def test_missing_port_raises(self):
        self.write_config({"port": 0, "token": "cfg"})
        with self.assertRaises(RuntimeError):
            core.load_agent_bridge_target(base_dir=str(self.base))

    def test_missing_token_raises(self):
        self.write_config({"port": 14675})
        with self.assertRaises(RuntimeError):
            core.load_agent_bridge_target(base_dir=str(self.base))


class SendAgentChatTest(_BridgeDirCase):
    def setUp(self):
        super().setUp()
        self.write_config({"port": 14675, "token": "cfg-token"})

    @staticmethod
    def _response(payload):
        resp = mock.MagicMock()
        resp.read.return_value = json.dumps(payload).encode("utf-8")
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = False
        return resp

    def test_posts_bearer_token_and_parses_reply(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["req"] = req
            captured["timeout"] = timeout
            return self._response({"choices": [{"message": {"content": "hello back"}}]})

        with mock.patch.object(core.urllib.request, "urlopen", side_effect=fake_urlopen):
            result = core.send_agent_chat("hi", base_dir=str(self.base))
        req = captured["req"]
        self.assertEqual(req.full_url, "http://127.0.0.1:14675/v1/chat/completions")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("Authorization"), "Bearer cfg-token")
        self.assertEqual(req.get_header("Content-type"), "application/json")
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body["model"], "agent-bridge.local/junie-lite")
        self.assertEqual(body["messages"], [{"role": "user", "content": "hi"}])
        self.assertEqual(captured["timeout"], 180)
        self.assertEqual(result, {"reply": "hello back", "model": "agent-bridge.local/junie-lite"})

    def test_explicit_model_and_timeout_are_used(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["req"] = req
            captured["timeout"] = timeout
            return self._response({"choices": [{"message": {"content": "ok"}}]})

        with mock.patch.object(core.urllib.request, "urlopen", side_effect=fake_urlopen):
            result = core.send_agent_chat(
                "hi", model="agent-bridge.local/kilo", base_dir=str(self.base), timeout=30)
        body = json.loads(captured["req"].data.decode("utf-8"))
        self.assertEqual(body["model"], "agent-bridge.local/kilo")
        self.assertEqual(captured["timeout"], 30)
        self.assertEqual(result["model"], "agent-bridge.local/kilo")

    def test_env_token_is_sent(self):
        os.environ["AGENT_BRIDGE_TOKEN"] = "env-token"
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["req"] = req
            return self._response({"choices": [{"message": {"content": "ok"}}]})

        with mock.patch.object(core.urllib.request, "urlopen", side_effect=fake_urlopen):
            core.send_agent_chat("hi", base_dir=str(self.base))
        self.assertEqual(captured["req"].get_header("Authorization"), "Bearer env-token")

    def test_empty_message_raises_value_error(self):
        with self.assertRaises(ValueError):
            core.send_agent_chat("   ", base_dir=str(self.base))

    def test_http_error_propagates_unchanged(self):
        err = urllib.error.HTTPError(
            "http://127.0.0.1:14675/v1/chat/completions", 502, "bad gateway", {}, io.BytesIO(b"{}"))
        with mock.patch.object(core.urllib.request, "urlopen", side_effect=err):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                core.send_agent_chat("hi", base_dir=str(self.base))
        self.assertIs(ctx.exception, err)


class NexusChatKeyTest(unittest.TestCase):
    def test_normal_message_returns_send(self):
        r = tui.nexus_handle_key("enter", "안녕", False, True, 80, 24)
        self.assertEqual(r["send"], "안녕")
        self.assertEqual(r["chat_input"], "")
        self.assertEqual(r["append"], ["silent> 안녕"])
        self.assertIsNone(r["command"])

    def test_monitor_commands_return_command_without_send(self):
        for cmd in ("/monitor", "/mon", "/모니터"):
            r = tui.nexus_handle_key("enter", cmd, False, True, 80, 24)
            self.assertEqual(r["command"], "monitor", cmd)
            self.assertNotIn("send", r)
            self.assertEqual(r["append"], [])

    def test_non_enter_keys_do_not_send(self):
        r = tui.nexus_handle_key("a", "h", False, True, 80, 24)
        self.assertNotIn("send", r)
        self.assertIsNone(r["command"])


class ChatWiringTest(unittest.TestCase):
    def test_tui_and_monitor_server_use_core_send_agent_chat(self):
        tui_text = (HERE / "tui.py").read_text(encoding="utf-8")
        srv_text = (HERE / "monitor-server.py").read_text(encoding="utf-8")
        self.assertIn("core.send_agent_chat(", tui_text)
        self.assertIn("core.send_agent_chat(", srv_text)
        # 가짜 템플릿 문구와 인라인 토큰 읽기를 제거했다
        self.assertNotIn("silent-tray chat 템플릿", tui_text)
        self.assertNotIn('cfg["token"]', srv_text)
        self.assertNotIn('cfg["port"]', srv_text)
        self.assertIn("agent-bridge 채팅에 연결됩니다", tui_text)
        # TUI는 백그라운드 스레드에서 호출하고 결과를 공유 큐로 합친다
        self.assertIn("chat_results", tui_text)
        self.assertIn('r.get("send")', tui_text)


class MonitorChatApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        self.config.write_text(json.dumps({"services": []}), encoding="utf-8")
        auth = self.dir / "monitor-auth.json"
        handler = monitor_server.make_handler(str(self.config), TOKEN, str(auth), 0)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)
        host, port = self.httpd.server_address[:2]
        self.base = "http://%s:%d" % (host, port)

    def _stop_server(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _post_chat(self, payload):
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.base + "/api/chat", data=data,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_api_chat_delegates_to_core_and_appends_chat_log(self):
        reply = {"reply": "pong", "model": "agent-bridge.local/junie-lite"}
        with mock.patch.object(core, "send_agent_chat", return_value=reply) as send, \
                mock.patch.object(monitor_server.tui_page, "add_chat") as add_chat:
            status, data = self._post_chat({"message": "ping"})
        self.assertEqual(status, 200)
        self.assertEqual(data, reply)
        send.assert_called_once_with("ping", model=None, base_dir=str(monitor_server.HERE))
        add_chat.assert_any_call("silent> ping")
        add_chat.assert_any_call("agent-bridge.local/junie-lite> pong")

    def test_api_chat_forwards_model_choice(self):
        reply = {"reply": "ok", "model": "agent-bridge.local/kilo"}
        with mock.patch.object(core, "send_agent_chat", return_value=reply) as send, \
                mock.patch.object(monitor_server.tui_page, "add_chat"):
            status, data = self._post_chat({"message": "ping", "model": "agent-bridge.local/kilo"})
        self.assertEqual(status, 200)
        self.assertEqual(data["model"], "agent-bridge.local/kilo")
        send.assert_called_once_with(
            "ping", model="agent-bridge.local/kilo", base_dir=str(monitor_server.HERE))

    def test_api_chat_returns_502_on_bridge_error(self):
        with mock.patch.object(core, "send_agent_chat", side_effect=RuntimeError("bridge down")):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self._post_chat({"message": "ping"})
        self.assertEqual(ctx.exception.code, 502)
        data = json.loads(ctx.exception.read().decode("utf-8"))
        self.assertIn("bridge down", data["error"])

    def test_api_chat_rejects_empty_message(self):
        with mock.patch.object(core, "send_agent_chat") as send:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self._post_chat({"message": "   "})
        self.assertEqual(ctx.exception.code, 400)
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
