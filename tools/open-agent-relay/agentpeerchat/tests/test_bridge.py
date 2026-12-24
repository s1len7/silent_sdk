from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import tempfile
import pathlib
import sys
import threading
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bridge import AgentPeerChatRelayBridge, load_bridges_from_config, parse_prompt


class TestParsePrompt(unittest.TestCase):
    def test_slash_model_routing(self):
        self.assertEqual(parse_prompt("/junie 안녕하세요", default_model="cline", allow_slash_model=True), ("junie", "안녕하세요"))
        self.assertEqual(parse_prompt("그냥 질문", default_model="cline", allow_slash_model=True), ("cline", "그냥 질문"))
        self.assertEqual(parse_prompt("/junie 안녕", default_model="cline", allow_slash_model=False), ("cline", "/junie 안녕"))


class TestBridgeEndToEnd(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.relay_should_fail = False
        self.inbox_items = [
            {"id": "msg_1", "thread_id": "thr_1", "content": "/junie 테스트", "acked_at": None},
            {"id": "msg_already", "thread_id": "thr_1", "content": "old", "acked_at": "2026-12-24T00:00:00Z"},
        ]
        parent = self

        class MockHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def _send(self, code, payload):
                data = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/api/v1/inbox":
                    parent.events.append("inbox")
                    self._send(200, {"items": parent.inbox_items})
                    return
                self._send(404, {"error": "not_found"})

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
                if self.path == "/v1/chat/completions":
                    parent.events.append(("relay", body["model"], body["messages"][0]["content"]))
                    if parent.relay_should_fail:
                        self._send(502, {"error": "upstream_failed"})
                        return
                    self._send(200, {"choices": [{"message": {"content": f"ok:{body['model']}:{body['messages'][0]['content']}"}}]})
                    return
                if self.path == "/api/v1/messages":
                    parent.events.append(("reply", body["thread_id"], body["type"], body["content"]))
                    self._send(201, {"message": {"id": "msg_reply"}})
                    return
                if self.path.startswith("/api/v1/messages/") and self.path.endswith("/ack"):
                    msg_id = self.path.split("/")[4]
                    parent.events.append(("ack", msg_id))
                    self._send(200, {"ok": True})
                    return
                self._send(404, {"error": "not_found"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{self.port}"
        self.bridge = AgentPeerChatRelayBridge(
            AgentPeerChat_url=url,
            AgentPeerChat_token="pc-tok",
            relay_url=url,
            relay_token="rl-tok",
            default_model="cline",
            allow_slash_model=True,
        )

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_poll_routes_replies_then_acks(self):
        handled = self.bridge.poll_once()
        self.assertEqual(handled, 1)
        self.assertEqual(
            self.events,
            [
                "inbox",
                ("relay", "junie", "테스트"),
                ("reply", "thr_1", "text", "ok:junie:테스트"),
                ("ack", "msg_1"),
            ],
        )

    def test_relay_failure_does_not_ack(self):
        self.relay_should_fail = True
        self.assertEqual(self.bridge.poll_once(), 0)
        self.assertEqual(self.bridge.poll_once(), 0)
        self.assertEqual(self.bridge.poll_once(), 0)
        relay_calls = [e for e in self.events if isinstance(e, tuple) and e[0] == "relay"]
        self.assertEqual(len(relay_calls), 2)
        self.assertFalse(any(isinstance(e, tuple) and e[0] == "ack" for e in self.events))


class TestLoadBridges(unittest.TestCase):
    def test_skips_profiles_without_token(self):
        config = {
            "AgentPeerChat_url": "http://127.0.0.1:9",
            "relay_url": "http://127.0.0.1:9",
            "relay_token_env": "TEST_RELAY_TOKEN",
            "poll_interval_sec": 5,
            "profiles": {
                "hermes": {"token_env": "TEST_HERMES_TOKEN", "default_model": "hermes"},
                "cline": {"token_env": "TEST_CLINE_TOKEN", "default_model": "cline"},
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            env = {"TEST_RELAY_TOKEN": "r", "TEST_HERMES_TOKEN": "h"}
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            os.environ.pop("TEST_CLINE_TOKEN", None)
            try:
                bridges, interval, skipped = load_bridges_from_config(path)
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
        self.assertEqual([name for name, _ in bridges], ["hermes"])
        self.assertEqual(skipped, ["cline"])
        self.assertEqual(interval, 5)


if __name__ == "__main__":
    unittest.main()
