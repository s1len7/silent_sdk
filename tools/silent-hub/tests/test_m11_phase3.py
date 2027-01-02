"""M11 3단계(CLI 에이전트 연동) 테스트.

agent-bridge만 유일한 실행 경로로 재사용하는지(셸 실행기 없음), 메시지·경로·답변 상한,
허용 별칭 목록, 브리지 다운 폴백, 409/429/502/504 매핑, 웹 API 인증·Origin 검사,
TUI·웹 배선을 실제 CLI 없이(더미 로컬 HTTP 브리지·주입 함수) 검증한다.
"""
import importlib.util
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import core_net  # noqa: E402
import tui  # noqa: E402
import tui_m11  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

spec = importlib.util.spec_from_file_location("monitor_server_m11_phase3", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-m11-phase3-token"  # secret-ok
BRIDGE_TOKEN = "bridge-secret-token-phase3"  # secret-ok


def _write_config(path):
    path.write_text(json.dumps({
        "appName": "silent-hub",
        "services": [],
        "tui": {"theme": "crt-green", "keybindings": {"prevView": "left", "nextView": "right"}},
    }, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_bridge_config(hub_dir, port, token=BRIDGE_TOKEN, prefix="", models=("devin", "claude"),
                         working_directory=None):
    bridge_dir = Path(hub_dir) / "agent-bridge"
    bridge_dir.mkdir(parents=True, exist_ok=True)
    raw = {
        "port": int(port),
        "token": token,
        "default_model": "devin",
        "models": {name: {"adapter": "cli", "enabled": True} for name in models},
    }
    if working_directory is not None:
        for route in raw["models"].values():
            route["working_directory"] = str(working_directory)
    if prefix:
        raw["model_id_prefix"] = prefix
    (bridge_dir / "config.json").write_text(json.dumps(raw), encoding="utf-8")


def _status_of(fn):
    with unittest.TestCase().assertRaises(tui_page.M11PathError) as ctx:
        fn()
    return ctx.exception.status, ctx.exception.message


def _ss(html):
    idx = html.index("SS = ") + len("SS = ")
    ss, _ = json.JSONDecoder().raw_decode(html[idx:])
    return ss


class _BridgeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        return

    def _authorized(self):
        return self.headers.get("Authorization") == "Bearer " + self.server.bridge_token

    def _send(self, code, obj):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except OSError:
            return

    def do_GET(self):
        if self.path in ("/health", "/v1/health"):
            return self._send(200, {"ok": True, "models": {
                m: {"adapter": "cli", "enabled": True, "registered": True}
                for m in self.server.bridge_models}})
        if self.path != "/v1/models":
            return self._send(404, {"error": {"message": "not found"}})
        if self.server.bridge_models_delay:
            time.sleep(self.server.bridge_models_delay)
        if not self._authorized():
            return self._send(401, {"error": {"message": "unauthorized"}})
        self._send(200, {"object": "list", "data": [{"id": i} for i in self.server.bridge_models]})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except ValueError:
            body = {}
        self.server.bridge_calls.append({"path": self.path, "body": body,
                                         "auth": self.headers.get("Authorization")})
        if not self._authorized():
            return self._send(401, {"error": {"message": "unauthorized"}})
        if self.server.bridge_mode == "429":
            return self._send(429, {"error": {"message": "concurrency limit"}})
        if self.server.bridge_mode == "500":
            return self._send(500, {"error": {"message": "agent failed"}})
        self._send(200, {
            "model": body.get("model"),
            "choices": [{"message": {"role": "assistant", "content": self.server.bridge_reply}}],
        })


class _DummyBridge:
    """로컬 더미 agent-bridge HTTP 서버(/v1/models·/v1/chat/completions)."""

    def __init__(self, token=BRIDGE_TOKEN, models=("devin", "claude"),
                 reply="더미 답변", mode="ok", models_delay=0):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _BridgeHandler)
        self.httpd.daemon_threads = True
        self.httpd.bridge_token = token
        self.httpd.bridge_models = list(models)
        self.httpd.bridge_calls = []
        self.httpd.bridge_reply = reply
        self.httpd.bridge_mode = mode
        self.httpd.bridge_models_delay = models_delay
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    @property
    def calls(self):
        return self.httpd.bridge_calls

    def set_reply(self, reply):
        self.httpd.bridge_reply = reply

    def set_mode(self, mode):
        self.httpd.bridge_mode = mode


class _RootFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        (self.root / "docs" / "sub").mkdir(parents=True)
        (self.root / "hello.txt").write_text("hello", encoding="utf-8")
        (self.root / "docs" / "a.txt").write_text("aaa", encoding="utf-8")
        self.outside = self.base / "outside"
        self.outside.mkdir()
        (self.outside / "secret.txt").write_text("secret", encoding="utf-8")
        self.has_symlink = True
        try:
            os.symlink(str(self.outside), str(self.root / "escape"))
            os.symlink(str(self.root / "hello.txt"), str(self.root / "link_in"))
        except (OSError, NotImplementedError):
            self.has_symlink = False
        # 개발 머신에 실제 agent-bridge/config.json이 있어도 단위 테스트는 격리된 빈 hub를 본다
        self.empty_hub = self.base / "empty-hub"
        self.empty_hub.mkdir()
        old_here = core.HERE
        core.HERE = str(self.empty_hub)
        self.addCleanup(lambda: setattr(core, "HERE", old_here))

    def agents_fn(self, base_dir=None):
        return ["devin", "claude"]


class M11AgentMessageTest(unittest.TestCase):
    def test_prompt_bounds(self):
        self.assertEqual(_status_of(lambda: tui_m11.m11_agent_message("", ["a.txt"]))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_agent_message("   ", ["a.txt"]))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_agent_message(None, ["a.txt"]))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_agent_message(123, ["a.txt"]))[0], 400)
        self.assertEqual(_status_of(lambda: tui_m11.m11_agent_message("가" * 2001, ["a.txt"]))[0], 413)
        msg = tui_m11.m11_agent_message("가" * 2000, ["a.txt"])
        self.assertTrue(msg.startswith("가" * 2000))

    def test_paths_validation(self):
        self.assertEqual(_status_of(lambda: tui_m11.m11_agent_message("hi", []))[0], 400)
        for bad in ("a.txt", None, {"a": 1}):
            self.assertEqual(_status_of(lambda b=bad: tui_m11._m11_agent_path_items(b))[0], 400, bad)
        self.assertEqual(_status_of(lambda: tui_m11._m11_agent_path_items(["a"] * 21))[0], 413)
        self.assertEqual(_status_of(lambda: tui_m11._m11_agent_path_items(["a", 5]))[0], 400)

    def test_message_contains_prompt_and_fenced_paths(self):
        msg = tui_m11.m11_agent_message("설명해 줘", ["docs/a.txt", "hello.txt"])
        self.assertIn("설명해 줘", msg)
        self.assertIn("```text\ndocs/a.txt\nhello.txt\n```", msg)
        self.assertTrue(msg.endswith("```"))
        self.assertEqual(msg.count("docs/a.txt"), 1)

    def test_message_8kb_bound(self):
        # 2000자 한글(6000바이트) + 경로 20개(각 3000바이트) = 8KB 초과 → 413
        paths = ["a" * 150 for _ in range(20)]
        status, message = _status_of(lambda: tui_m11.m11_agent_message("가" * 2000, paths))
        self.assertEqual(status, 413)
        self.assertIn("too large", message)

    def test_clip_reply_bounds(self):
        small = tui_m11.m11_clip_reply("첫 줄\n둘째 줄")
        self.assertFalse(small["truncated"])
        self.assertEqual(small["line_count"], 2)
        self.assertEqual(small["bytes"], len("첫 줄\n둘째 줄".encode("utf-8")))

        many = tui_m11.m11_clip_reply("\n".join("line %d" % i for i in range(250)))
        self.assertTrue(many["truncated"])
        self.assertEqual(many["line_count"], 200)
        self.assertEqual(len(many["text"].splitlines()), 200)
        self.assertTrue(many["text"].startswith("line 0"))
        self.assertTrue(many["text"].endswith("line 199"))

        big = tui_m11.m11_clip_reply("가" * 15000)
        self.assertTrue(big["truncated"])
        self.assertLessEqual(big["bytes"], tui_m11.M11_AGENT_REPLY_MAX_BYTES)
        self.assertEqual(big["bytes"], len(big["text"].encode("utf-8")))
        self.assertNotIn("\ufffd", big["text"])


class M11AgentPathTest(_RootFixture):
    def test_normalizes_relative_posix_paths(self):
        paths = tui_m11._m11_agent_paths(
            ["docs/a.txt", "hello.txt", "docs\\a.txt", "docs"], self.root)
        self.assertEqual(paths, ["docs/a.txt", "hello.txt", "docs"])
        self.assertEqual(tui_m11._m11_agent_paths(["docs/sub"], self.root), ["docs/sub"])

    def test_boundary_and_invalid_paths(self):
        cases = [
            ("../x", 400),
            ("docs/../hello.txt", 400),
            (str(self.outside / "secret.txt"), 403),
            ("missing.txt", 404),
            ("", 400),
            ("   ", 400),
            (".", 400),
            (str(self.root), 400),
            ("hello\x00.txt", 400),
            ("hello\ntxt", 400),
            ("hello`txt", 400),
            ("hello.txt\x7f", 400),
        ]
        for raw, expected in cases:
            status, message = _status_of(lambda r=raw: tui_m11._m11_agent_paths([r], self.root))
            self.assertEqual(status, expected, (raw, message))

    def test_symlink_escape_blocked_and_inside_symlink_normalized(self):
        if not self.has_symlink:
            self.skipTest("symlinks unavailable")
        status, _ = _status_of(lambda: tui_m11._m11_agent_paths(["escape"], self.root))
        self.assertEqual(status, 403)
        status, _ = _status_of(lambda: tui_m11._m11_agent_paths(["escape/secret.txt"], self.root))
        self.assertEqual(status, 403)
        self.assertEqual(tui_m11._m11_agent_paths(["link_in"], self.root), ["hello.txt"])

    def test_normalized_symlink_target_with_backtick_is_rejected(self):
        # 이름이 멀쩡한 심볼릭 링크라도 루트 안 실제 대상 파일명에 백틱·제어문자가 있으면 400
        try:
            weird = self.root / "we`ird.txt"
            weird.write_text("x", encoding="utf-8")
            os.symlink(str(weird), str(self.root / "safe_alias"))
        except (OSError, NotImplementedError):
            self.skipTest("weird filename or symlink unavailable")
        status, _ = _status_of(lambda: tui_m11._m11_agent_paths(["safe_alias"], self.root))
        self.assertEqual(status, 400)


class M11AgentListTest(_RootFixture):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"AGENT_BRIDGE_TOKEN": BRIDGE_TOKEN})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_normalizes_and_filters_active_aliases(self):
        info = tui_m11.m11_list_agents(agents_fn=lambda base_dir=None: [
            {"alias": "devin", "id": "devin"}, "claude", {"alias": "bad alias"},
            {"alias": "devin", "id": "dup"}, 5, {"alias": "-bad"},
        ])
        self.assertTrue(info["bridge"])
        self.assertEqual([a["alias"] for a in info["agents"]], ["devin", "claude"])
        self.assertEqual(info["default"], "devin")
        self.assertEqual(info["agents"][0], {"alias": "devin", "id": "devin", "label": "devin"})

    def test_bridge_down_returns_false_without_raising(self):
        def boom(base_dir=None):
            raise OSError("connection refused")
        info = tui_m11.m11_list_agents(agents_fn=boom)
        self.assertFalse(info["bridge"])
        self.assertEqual(info["agents"], [])
        self.assertEqual(info["default"], "")
        self.assertEqual(info["error"], "agent bridge unavailable")

    def test_list_agent_models_reads_bridge_models_and_folds_prefix(self):
        bridge = _DummyBridge(models=(
            "agent-bridge/devin-tagged",
            "agent-bridge/claude-sonnet-4",
            "agent-bridge/claude-opus-4",
        )).start()
        self.addCleanup(bridge.stop)
        hub = self.base / "hub"
        _write_bridge_config(hub, bridge.port, prefix="agent-bridge")
        models = core.list_agent_models(base_dir=str(hub), timeout=2)
        self.assertEqual([m["alias"] for m in models], ["devin", "claude"])
        self.assertEqual(models[0]["id"], "agent-bridge/devin-tagged")
        self.assertEqual(models[0]["label"], "devin")
        self.assertEqual(models[1]["id"], "agent-bridge/claude-sonnet-4")

    def test_list_agent_models_falls_back_to_health_on_cold_timeout(self):
        bridge = _DummyBridge(models=("devin", "claude"), models_delay=1.0).start()
        self.addCleanup(bridge.stop)
        hub = self.base / "hub-cold"
        _write_bridge_config(hub, bridge.port)
        started = time.monotonic()
        models = core.list_agent_models(base_dir=str(hub), timeout=0.25)
        elapsed = time.monotonic() - started
        self.assertEqual([m["alias"] for m in models], ["claude", "devin"])
        self.assertLess(elapsed, 0.9)

    def test_list_agent_models_without_prefix_and_missing_config(self):
        bridge = _DummyBridge(models=("devin", "claude")).start()
        self.addCleanup(bridge.stop)
        hub = self.base / "hub2"
        _write_bridge_config(hub, bridge.port)
        models = core.list_agent_models(base_dir=str(hub), timeout=2)
        self.assertEqual(models, [
            {"alias": "devin", "id": "devin", "label": "devin"},
            {"alias": "claude", "id": "claude", "label": "claude"},
        ])
        with self.assertRaises(Exception):
            core.list_agent_models(base_dir=str(self.base / "no-such-hub"), timeout=1)

    def test_alias_fold_rules(self):
        self.assertEqual(core_net._agent_model_alias("pre/claude-sonnet", "pre", ["devin", "claude"]), "claude")
        self.assertEqual(core_net._agent_model_alias("pre/devin-tagged", "pre", ["devin", "claude"]), "devin")
        self.assertEqual(core_net._agent_model_alias("devin", "pre", ["devin"]), "devin")
        self.assertEqual(core_net._agent_model_alias("unrelated", "pre", ["devin"]), "unrelated")
        self.assertEqual(core_net._agent_model_alias("", "pre", ["devin"]), "")

    def test_working_directory_helper(self):
        hub = self.base / "wdhub"
        _write_bridge_config(hub, 1, working_directory=str(self.base))
        self.assertEqual(core.agent_bridge_working_directory("devin", base_dir=str(hub)),
                         os.path.realpath(str(self.base)))
        self.assertIsNone(core.agent_bridge_working_directory("other", base_dir=str(hub)))
        self.assertIsNone(core.agent_bridge_working_directory("devin", base_dir=str(self.base / "nope")))
        plain = self.base / "plainhub"
        _write_bridge_config(plain, 1)
        self.assertIsNone(core.agent_bridge_working_directory("devin", base_dir=str(plain)))
        # fallback_models route의 working_directory까지 함께 돌려준다
        fb_hub = self.base / "fbhub"
        _write_bridge_config(fb_hub, 1, working_directory=str(self.root))
        cfg = fb_hub / "agent-bridge" / "config.json"
        raw = json.loads(cfg.read_text(encoding="utf-8"))
        raw["models"]["devin"]["fallback_models"] = ["claude"]
        raw["models"]["claude"]["working_directory"] = str(self.outside)
        cfg.write_text(json.dumps(raw), encoding="utf-8")
        self.assertEqual(
            core.agent_bridge_working_directories("devin", base_dir=str(fb_hub)),
            [os.path.realpath(str(self.root)), os.path.realpath(str(self.outside))])
        # 비활성 fallback은 bridge가 건너뛰므로 검사에서도 제외한다
        raw["models"]["claude"]["enabled"] = False
        cfg.write_text(json.dumps(raw), encoding="utf-8")
        self.assertEqual(
            core.agent_bridge_working_directories("devin", base_dir=str(fb_hub)),
            [os.path.realpath(str(self.root))])
        # fallback의 fallback은 bridge가 펼치지 않으므로 검사하지 않는다
        raw["models"]["claude"]["enabled"] = True
        raw["models"]["claude"]["working_directory"] = str(self.root)
        third = self.base / "third"
        third.mkdir()
        raw["models"]["claude"]["fallback_models"] = ["third"]
        raw["models"]["third"] = {"adapter": "cli", "enabled": True,
                                   "working_directory": str(third)}
        cfg.write_text(json.dumps(raw), encoding="utf-8")
        self.assertEqual(
            core.agent_bridge_working_directories("devin", base_dir=str(fb_hub)),
            [os.path.realpath(str(self.root))])
        # 어댑터가 등록되지 않아 /v1/models 활성 목록에 없는 fallback은 제외한다
        raw["models"]["claude"]["working_directory"] = str(self.outside)
        cfg.write_text(json.dumps(raw), encoding="utf-8")
        self.assertEqual(
            core.agent_bridge_working_directories(
                "devin", base_dir=str(fb_hub), active_aliases=["devin"]),
            [os.path.realpath(str(self.root))])


class M11AgentRunTest(_RootFixture):
    def setUp(self):
        super().setUp()
        self.hub = self.base / "hub"
        _write_bridge_config(self.hub, 1, working_directory=str(self.root))
        old_here = core.HERE
        core.HERE = str(self.hub)
        self.addCleanup(lambda: setattr(core, "HERE", old_here))

    def _spy(self, reply="답변입니다", raise_exc=None):
        calls = []

        def chat_fn(message, model=None, base_dir=None, timeout=None):
            calls.append({"message": message, "model": model,
                          "base_dir": base_dir, "timeout": timeout})
            if raise_exc is not None:
                raise raise_exc
            return {"reply": reply, "model": model}

        return calls, chat_fn

    def test_run_success_builds_message_and_attrs(self):
        calls, chat_fn = self._spy("답변입니다")
        res = tui_m11.m11_run_agent(
            "devin", "설명해 줘", ["docs/a.txt"], root=str(self.root),
            chat_fn=chat_fn, agents_fn=self.agents_fn)
        self.assertTrue(res["ok"])
        self.assertEqual(res["agent"], "devin")
        self.assertEqual(res["reply"], "답변입니다")
        self.assertFalse(res["truncated"])
        self.assertEqual(res["line_count"], 1)
        self.assertEqual(res["bytes"], len("답변입니다".encode("utf-8")))
        self.assertEqual(res["paths"], ["docs/a.txt"])
        self.assertEqual(res["root"], str(self.root))
        self.assertGreaterEqual(res["elapsed_ms"], 0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["model"], "devin")
        self.assertEqual(calls[0]["timeout"], tui_m11.M11_AGENT_TIMEOUT)
        self.assertIn("설명해 줘", calls[0]["message"])
        self.assertIn("```text\ndocs/a.txt\n```", calls[0]["message"])

    def test_custom_timeout_passed(self):
        calls, chat_fn = self._spy()
        tui_m11.m11_run_agent("devin", "hi", ["hello.txt"], root=str(self.root),
                              timeout=7, chat_fn=chat_fn, agents_fn=self.agents_fn)
        self.assertEqual(calls[0]["timeout"], 7)

    def test_alias_allowlist_rejects_unknown_without_calling_chat(self):
        calls, chat_fn = self._spy()
        status, _ = _status_of(lambda: tui_m11.m11_run_agent(
            "other", "hi", ["hello.txt"], root=str(self.root),
            chat_fn=chat_fn, agents_fn=self.agents_fn))
        self.assertEqual(status, 400)
        self.assertEqual(calls, [])
        # 형식이 잘못된 별칭(셸 메타문자 포함)은 브리지 목록 전에 400
        for bad in ("devin;rm -rf /", "../devin", "", "a" * 65, None, 7):
            status, _ = _status_of(lambda b=bad: tui_m11.m11_run_agent(
                b, "hi", ["hello.txt"], root=str(self.root),
                chat_fn=chat_fn, agents_fn=self.agents_fn))
            self.assertEqual(status, 400, bad)
        self.assertEqual(calls, [])

    def test_bridge_down_is_503(self):
        calls, chat_fn = self._spy()

        def boom(base_dir=None):
            raise OSError("down")
        status, message = _status_of(lambda: tui_m11.m11_run_agent(
            "devin", "hi", ["hello.txt"], root=str(self.root),
            chat_fn=chat_fn, agents_fn=boom))
        self.assertEqual(status, 503)
        self.assertIn("bridge", message)
        self.assertEqual(calls, [])

    def test_reply_is_clamped(self):
        _, chat_fn = self._spy("\n".join("line %d" % i for i in range(250)))
        res = tui_m11.m11_run_agent("devin", "hi", ["hello.txt"], root=str(self.root),
                                    chat_fn=chat_fn, agents_fn=self.agents_fn)
        self.assertTrue(res["truncated"])
        self.assertEqual(res["line_count"], 200)
        self.assertEqual(len(res["reply"].splitlines()), 200)

        _, chat_fn = self._spy("x" * (40 * 1024))
        res = tui_m11.m11_run_agent("devin", "hi", ["hello.txt"], root=str(self.root),
                                    chat_fn=chat_fn, agents_fn=self.agents_fn)
        self.assertTrue(res["truncated"])
        self.assertLessEqual(res["bytes"], tui_m11.M11_AGENT_REPLY_MAX_BYTES)

    def test_timeout_maps_to_504_and_lock_released(self):
        for exc in (TimeoutError("timed out"),
                    urllib.error.URLError(TimeoutError("timed out"))):
            _, chat_fn = self._spy(raise_exc=exc)
            status, _ = _status_of(lambda c=chat_fn: tui_m11.m11_run_agent(
                "devin", "hi", ["hello.txt"], root=str(self.root),
                chat_fn=c, agents_fn=self.agents_fn))
            self.assertEqual(status, 504, exc)
            self.assertTrue(tui_m11.M11_AGENT_LOCK.acquire(blocking=False))
            tui_m11.M11_AGENT_LOCK.release()

    def test_bridge_errors_map_to_502_and_429(self):
        err_500 = urllib.error.HTTPError("http://127.0.0.1/v1/chat/completions", 500,
                                         "Server Error", {}, None)
        err_429 = urllib.error.HTTPError("http://127.0.0.1/v1/chat/completions", 429,
                                         "Too Many Requests", {}, None)
        for exc, expected in (
            (err_500, 502),
            (err_429, 429),
            (urllib.error.URLError("connection refused"), 502),
            (ValueError("bad"), 502),
        ):
            _, chat_fn = self._spy(raise_exc=exc)
            status, _ = _status_of(lambda c=chat_fn: tui_m11.m11_run_agent(
                "devin", "hi", ["hello.txt"], root=str(self.root),
                chat_fn=c, agents_fn=self.agents_fn))
            self.assertEqual(status, expected, exc)
        # 응답에 reply가 없으면 502
        status, _ = _status_of(lambda: tui_m11.m11_run_agent(
            "devin", "hi", ["hello.txt"], root=str(self.root),
            chat_fn=lambda message, model=None, base_dir=None, timeout=None: {"model": model},
            agents_fn=self.agents_fn))
        self.assertEqual(status, 502)

    def test_global_lock_conflict_is_409(self):
        calls, chat_fn = self._spy()
        self.assertTrue(tui_m11.M11_AGENT_LOCK.acquire(blocking=False))
        self.addCleanup(lambda: tui_m11.M11_AGENT_LOCK.release()
                        if tui_m11.M11_AGENT_LOCK.locked() else None)
        try:
            status, message = _status_of(lambda: tui_m11.m11_run_agent(
                "devin", "hi", ["hello.txt"], root=str(self.root),
                chat_fn=chat_fn, agents_fn=self.agents_fn))
            self.assertEqual(status, 409)
            self.assertIn("running", message)
            self.assertEqual(calls, [])
        finally:
            tui_m11.M11_AGENT_LOCK.release()

    def test_working_directory_mismatch_is_400(self):
        other = self.base / "other-repo"
        other.mkdir()
        (other / "hello.txt").write_text("other", encoding="utf-8")
        calls, chat_fn = self._spy()
        status, message = _status_of(lambda: tui_m11.m11_run_agent(
            "devin", "hi", ["hello.txt"], root=str(other),
            chat_fn=chat_fn, agents_fn=self.agents_fn))
        self.assertEqual(status, 400)
        self.assertIn("working directory", message)
        self.assertEqual(calls, [])

    def test_fallback_route_working_directory_mismatch_is_400(self):
        other = self.base / "other-fallback"
        other.mkdir()
        hub = self.base / "hub-fallback"
        _write_bridge_config(hub, 1, working_directory=str(self.root))
        cfg = hub / "agent-bridge" / "config.json"
        raw = json.loads(cfg.read_text(encoding="utf-8"))
        raw["models"]["devin"]["fallback_models"] = ["claude"]
        raw["models"]["claude"]["working_directory"] = str(other)
        cfg.write_text(json.dumps(raw), encoding="utf-8")
        old_here = core.HERE
        core.HERE = str(hub)
        try:
            calls, chat_fn = self._spy()
            status, message = _status_of(lambda: tui_m11.m11_run_agent(
                "devin", "hi", ["hello.txt"], root=str(self.root),
                chat_fn=chat_fn, agents_fn=self.agents_fn))
            self.assertEqual(status, 400)
            self.assertIn("working directory", message)
            self.assertEqual(calls, [])
            # fallback이 활성 별칭 목록에 없으면(어댑터 미등록) bridge가 건너뛰므로 통과한다
            calls, chat_fn = self._spy()
            res = tui_m11.m11_run_agent(
                "devin", "hi", ["hello.txt"], root=str(self.root), base_dir=str(hub),
                chat_fn=chat_fn, agents_fn=lambda base_dir=None: ["devin"])
            self.assertTrue(res["ok"])
            self.assertEqual(len(calls), 1)
        finally:
            core.HERE = old_here
        # M11 표시 별칭 형식 밖(_로 시작)이지만 bridge가 실행하는 fallback도 검사한다
        raw["models"]["devin"]["fallback_models"] = ["_backup"]
        raw["models"]["_backup"] = {"adapter": "cli", "enabled": True,
                                     "working_directory": str(other)}
        cfg.write_text(json.dumps(raw), encoding="utf-8")
        calls, chat_fn = self._spy()
        status, message = _status_of(lambda: tui_m11.m11_run_agent(
            "devin", "hi", ["hello.txt"], root=str(self.root), base_dir=str(hub),
            chat_fn=chat_fn, agents_fn=lambda base_dir=None: ["devin", "_backup"]))
        self.assertEqual(status, 400)
        self.assertIn("working directory", message)
        self.assertEqual(calls, [])

    def test_validation_errors_before_chat(self):
        calls, chat_fn = self._spy()
        for args, expected in (
            (("devin", "", ["hello.txt"]), 400),
            (("devin", "가" * 2001, ["hello.txt"]), 413),
            (("devin", "hi", []), 400),
            (("devin", "hi", ["../x"]), 400),
            (("devin", "hi", ["missing.txt"]), 404),
            (("devin", "hi", [str(self.outside / "secret.txt")]), 403),
        ):
            status, _ = _status_of(lambda a=args: tui_m11.m11_run_agent(
                a[0], a[1], a[2], root=str(self.root),
                chat_fn=chat_fn, agents_fn=self.agents_fn))
            self.assertEqual(status, expected, args)
        self.assertEqual(calls, [])


class M11AgentPayloadTest(_RootFixture):
    def test_agents_payload_shape_and_bridge_down(self):
        data = tui_page.m11_agents_payload(
            {"root": [str(self.root)]}, root=str(self.root), agents_fn=self.agents_fn)
        self.assertTrue(data["ok"])
        self.assertTrue(data["bridge"])
        self.assertEqual([a["alias"] for a in data["agents"]], ["devin", "claude"])
        self.assertEqual(data["default"], "devin")
        self.assertEqual(data["root"], str(self.root))
        self.assertEqual(data["root_label"], "repo")
        self.assertEqual(data["limits"], {"maxPaths": 20, "maxPrompt": 2000, "timeoutSeconds": 120})

        def boom(base_dir=None):
            raise OSError("down")
        down = tui_page.m11_agents_payload(
            {}, root=str(self.root), agents_fn=boom)
        self.assertTrue(down["ok"])
        self.assertFalse(down["bridge"])
        self.assertEqual(down["agents"], [])
        self.assertEqual(down["error"], "agent bridge unavailable")

        status, _ = _status_of(lambda: tui_page.m11_agents_payload(
            {"root": [str(self.outside)]}, root=str(self.root)))
        self.assertEqual(status, 403)

    def test_agent_payload_wraps_run_agent_and_roots(self):
        calls = []

        def chat_fn(message, model=None, base_dir=None, timeout=None):
            calls.append((message, model))
            return {"reply": "ok", "model": model}

        body = {"agent": "devin", "prompt": "설명해 줘", "paths": ["hello.txt"]}
        data = tui_page.m11_agent_payload(
            body, root=str(self.root), chat_fn=chat_fn, agents_fn=self.agents_fn)
        self.assertTrue(data["ok"])
        self.assertEqual(data["reply"], "ok")
        self.assertEqual(data["paths"], ["hello.txt"])
        self.assertEqual(data["root"], str(self.root))
        self.assertEqual(data["root_label"], "repo")
        self.assertIn({"path": str(self.root), "label": "repo"}, data["roots"])
        self.assertEqual(len(calls), 1)

    def test_agent_payload_rejects_bad_body_and_root(self):
        calls = []

        def chat_fn(message, model=None, base_dir=None, timeout=None):
            calls.append(message)
            return {"reply": "ok", "model": model}

        def payload(body):
            return tui_page.m11_agent_payload(
                body, root=str(self.root), chat_fn=chat_fn, agents_fn=self.agents_fn)

        self.assertEqual(_status_of(lambda: payload(
            {"root": False, "agent": "devin", "prompt": "hi", "paths": ["hello.txt"]}))[0], 400)
        self.assertEqual(_status_of(lambda: payload(
            {"root": "bad\0root", "agent": "devin", "prompt": "hi",
             "paths": ["hello.txt"]}))[0], 400)
        self.assertEqual(_status_of(lambda: payload(
            {"root": str(self.outside), "agent": "devin", "prompt": "hi",
             "paths": ["hello.txt"]}))[0], 403)
        self.assertEqual(_status_of(lambda: payload(
            {"agent": "other", "prompt": "hi", "paths": ["hello.txt"]}))[0], 400)
        self.assertEqual(_status_of(lambda: payload(
            {"agent": "devin", "prompt": "hi", "paths": []}))[0], 400)
        self.assertEqual(_status_of(lambda: payload(
            {"agent": "devin", "prompt": "hi", "paths": ["../x"]}))[0], 400)
        self.assertEqual(_status_of(lambda: payload(
            {"agent": "devin", "prompt": "hi", "paths": ["hello.txt"] * 21}))[0], 413)
        self.assertEqual(calls, [])


class M11AgentApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        (self.root / "docs").mkdir(parents=True)
        (self.root / "hello.txt").write_text("hello api", encoding="utf-8")
        (self.root / "docs" / "a.txt").write_text("aaa", encoding="utf-8")
        self.outside = self.base / "outside"
        self.outside.mkdir()
        (self.outside / "secret.txt").write_text("secret", encoding="utf-8")
        self.has_symlink = True
        try:
            os.symlink(str(self.outside), str(self.root / "escape"))
        except (OSError, NotImplementedError):
            self.has_symlink = False
        self.bridge = _DummyBridge(reply="에이전트 답변입니다").start()
        self.addCleanup(self.bridge.stop)
        patcher = mock.patch.dict(os.environ, {"AGENT_BRIDGE_TOKEN": BRIDGE_TOKEN})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.hub = self.base / "hub"
        _write_bridge_config(self.hub, self.bridge.port, working_directory=str(self.root))
        old_here = core.HERE
        core.HERE = str(self.hub)
        self.addCleanup(lambda: setattr(core, "HERE", old_here))
        self.config = self.base / "tray-config.json"
        _write_config(self.config)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), monitor_server.make_handler(
            str(self.config), TOKEN, str(self.base / "auth.json"), 0, repo_root=str(self.root)))
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)
        host, port = self.httpd.server_address[:2]
        self.api = "http://%s:%d" % (host, port)

    def _stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _post(self, path, payload, headers=None):
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.api + path, data=data, method="POST",
            headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _get(self, path):
        try:
            with urllib.request.urlopen(self.api + path, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_get_agents_uses_read_allowed_and_lists_active_aliases(self):
        # /api/m11/list와 같은 read_allowed라 루프백은 토큰 없이도 읽혀 화면이 유지된다
        status, local = self._get("/api/m11/agents")
        self.assertEqual(status, 200, local)
        self.assertTrue(local["bridge"])
        self.assertEqual([a["alias"] for a in local["agents"]], ["devin", "claude"])
        status, data = self._get("/api/m11/agents?t=" + TOKEN + "&root=" + urllib.request.quote(str(self.root)))
        self.assertEqual(status, 200, data)
        self.assertEqual(data["agents"], local["agents"])
        self.assertEqual(data["default"], "devin")
        self.assertEqual(data["root_label"], "repo")
        self.assertEqual(data["limits"]["maxPaths"], 20)
        status, data = self._get("/api/m11/agents?t=" + TOKEN + "&root="
                                 + urllib.request.quote(str(self.outside)))
        self.assertEqual(status, 403, data)

    def test_get_agents_requires_auth_from_non_loopback(self):
        # read_allowed는 루프백만 허용한다. 비루프백 클라이언트에서는 비인증 GET·POST가 401이다.
        base_handler = monitor_server.make_handler(
            str(self.config), TOKEN, str(self.base / "auth2.json"), 0, repo_root=str(self.root))

        class NonLoopbackHandler(base_handler):
            def setup(self):
                super().setup()
                self.client_address = ("192.0.2.10", 40000)  # TEST-NET-1(비루프백·비CGNAT)

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), NonLoopbackHandler)
        httpd.daemon_threads = True
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base = "http://127.0.0.1:%d" % httpd.server_address[1]

        def get(path):
            try:
                with urllib.request.urlopen(base + path, timeout=5) as resp:
                    return resp.status, json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                return exc.code, json.loads(exc.read().decode("utf-8"))
        try:
            status, data = get("/api/m11/agents")
            self.assertEqual(status, 401, data)
            status, data = get("/api/m11/agents?t=" + TOKEN)
            self.assertEqual(status, 200, data)
            self.assertTrue(data["bridge"])
            self.assertEqual([a["alias"] for a in data["agents"]], ["devin", "claude"])
            req = urllib.request.Request(
                base + "/api/m11/agent", method="POST",
                data=json.dumps({"agent": "devin", "prompt": "hi",
                                 "paths": ["hello.txt"]}).encode("utf-8"),
                headers={"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 401)
            ctx.exception.close()
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)

    def test_post_agent_requires_auth_and_origin(self):
        valid = {"agent": "devin", "prompt": "설명해 줘", "paths": ["hello.txt"]}
        status, data = self._post("/api/m11/agent", valid)
        self.assertEqual(status, 401, data)
        # 루프백이어도 read_allowed가 아니라 authenticated를 요구한다
        status, data = self._post("/api/m11/agent?t=" + TOKEN, valid,
                                  headers={"Origin": "http://evil.example", "Host": "127.0.0.1"})
        self.assertEqual(status, 403, data)
        self.assertIn("origin", data.get("error", ""))
        self.assertEqual(self.bridge.calls, [])

    def test_post_agent_success_no_secret_or_body_in_log(self):
        logs = []

        def fake_log(level, msg, **fields):
            logs.append((level, msg, fields))

        payload = {"root": str(self.root), "agent": "devin",
                   "prompt": "비밀 프롬프트 본문", "paths": ["hello.txt", "docs/a.txt"]}
        with mock.patch.object(monitor_server.silent_log, "log", side_effect=fake_log):
            status, data = self._post("/api/m11/agent?t=" + TOKEN, payload)
        self.assertEqual(status, 200, data)
        self.assertTrue(data["ok"])
        self.assertEqual(data["agent"], "devin")
        self.assertEqual(data["reply"], "에이전트 답변입니다")
        self.assertFalse(data["truncated"])
        self.assertEqual(data["line_count"], 1)
        self.assertEqual(data["paths"], ["hello.txt", "docs/a.txt"])
        self.assertEqual(data["root"], str(self.root))
        self.assertEqual(data["root_label"], "repo")
        self.assertIn({"path": str(self.root), "label": "repo"}, data["roots"])
        self.assertIsInstance(data["elapsed_ms"], int)

        # 더미 브리지가 받은 요청 확인(모델=별칭, 메시지에 프롬프트+펜스 경로)
        self.assertEqual(len(self.bridge.calls), 1)
        body = self.bridge.calls[0]["body"]
        self.assertEqual(body["model"], "devin")
        content = body["messages"][0]["content"]
        self.assertIn("비밀 프롬프트 본문", content)
        self.assertIn("```text\nhello.txt\ndocs/a.txt\n```", content)
        self.assertEqual(self.bridge.calls[0]["auth"], "Bearer " + BRIDGE_TOKEN)

        # 응답에는 브리지 토큰이, 로그에는 프롬프트·답변 본문·토큰이 없다(응답의 reply는 클램프한 답변)
        self.assertNotIn(BRIDGE_TOKEN, json.dumps(data, ensure_ascii=False))
        self.assertNotIn(TOKEN, json.dumps(data, ensure_ascii=False))
        records = [r for r in logs if r[1] == "m11 agent via web"]
        self.assertEqual(len(records), 1)
        level, msg, fields = records[0]
        self.assertEqual(level, "info")
        self.assertEqual(fields.get("agent"), "devin")
        self.assertEqual(fields.get("paths"), 2)
        self.assertIn("elapsed_ms", fields)
        dumped = json.dumps(fields, ensure_ascii=False)
        for secret in (BRIDGE_TOKEN, TOKEN, "비밀 프롬프트 본문", "에이전트 답변입니다"):
            self.assertNotIn(secret, dumped)

    def test_post_agent_boundary_and_validation_errors(self):
        q = "/api/m11/agent?t=" + TOKEN
        base = {"agent": "devin", "prompt": "hi", "paths": ["hello.txt"]}

        def send(changes):
            payload = dict(base)
            payload.update(changes)
            return self._post(q, payload)

        status, data = send({"prompt": ""})
        self.assertEqual(status, 400, data)
        status, data = send({"prompt": "가" * 2001})
        self.assertEqual(status, 413, data)
        status, data = send({"agent": "other"})
        self.assertEqual(status, 400, data)
        status, data = send({"agent": "devin;id"})
        self.assertEqual(status, 400, data)
        status, data = send({"paths": []})
        self.assertEqual(status, 400, data)
        status, data = send({"paths": ["../x"]})
        self.assertEqual(status, 400, data)
        status, data = send({"paths": [str(self.outside / "secret.txt")]})
        self.assertEqual(status, 403, data)
        status, data = send({"paths": ["missing.txt"]})
        self.assertEqual(status, 404, data)
        status, data = send({"paths": ["hello.txt"] * 21})
        self.assertEqual(status, 413, data)
        status, data = send({"paths": ["hello\x00.txt"]})
        self.assertEqual(status, 400, data)
        status, data = send({"root": str(self.outside)})
        self.assertEqual(status, 403, data)
        status, data = send({"root": False})
        self.assertEqual(status, 400, data)
        # 선택한 루트가 에이전트 working_directory와 다르면 400(허용된 조상 루트로 시험)
        roots = tui_page.m11_roots(str(self.root))
        alt_root = next((p for p in roots
                         if os.path.realpath(p) != os.path.realpath(str(self.root))
                         and os.path.realpath(str(self.root)).startswith(os.path.realpath(p))), None)
        if alt_root is None:
            self.skipTest("no allowed ancestor root for working-directory mismatch test")
        status, data = self._post(q, {"root": alt_root, "agent": "devin", "prompt": "hi",
                                      "paths": [str(self.root / "hello.txt")]})
        self.assertEqual(status, 400, data)
        self.assertIn("working directory", data.get("error", ""))
        status, data = self._post(q, {"agent": "devin", "prompt": "hi", "paths": "hello.txt"})
        self.assertEqual(status, 400, data)
        self.assertEqual(self.bridge.calls, [])

    def test_bridge_429_502_and_down_fallback(self):
        q = "/api/m11/agent?t=" + TOKEN
        payload = {"agent": "devin", "prompt": "hi", "paths": ["hello.txt"]}
        self.bridge.set_mode("429")
        status, data = self._post(q, payload)
        self.assertEqual(status, 429, data)
        self.assertIn("busy", data.get("error", ""))
        self.bridge.set_mode("500")
        status, data = self._post(q, payload)
        self.assertEqual(status, 502, data)
        self.bridge.set_mode("ok")

        # 브리지가 내려가면 GET은 bridge:false로 200, POST는 503
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        closed_port = probe.getsockname()[1]
        probe.close()
        down_hub = self.base / "hub-down"
        _write_bridge_config(down_hub, closed_port)
        old_here = core.HERE
        core.HERE = str(down_hub)
        try:
            status, data = self._get("/api/m11/agents?t=" + TOKEN)
            self.assertEqual(status, 200, data)
            self.assertTrue(data["ok"])
            self.assertFalse(data["bridge"])
            self.assertEqual(data["agents"], [])
            self.assertEqual(data["error"], "agent bridge unavailable")
            status, data = self._post(q, payload)
            self.assertEqual(status, 503, data)
            self.assertIn("bridge", data.get("error", ""))
        finally:
            core.HERE = old_here

    def test_large_reply_is_clamped_over_http(self):
        self.bridge.set_reply("\n".join("응답 %d" % i for i in range(260)))
        status, data = self._post("/api/m11/agent?t=" + TOKEN,
                                  {"agent": "devin", "prompt": "hi", "paths": ["hello.txt"]})
        self.assertEqual(status, 200, data)
        self.assertTrue(data["truncated"])
        self.assertEqual(data["line_count"], 200)
        self.assertEqual(len(data["reply"].splitlines()), 200)


class M11Phase3WiringTest(unittest.TestCase):
    def test_tui_dispatch_wiring(self):
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        for needle in (
            "m11_agent_targets", "m11_list_agents", "m11_run_agent",
            "start_m11_agent", "m11_agent_results", "m11_open_agent_prompt",
            "m11_agent_prompt", "m11_active_prompt", "m11_active_menu_items",
            'm11_ext.get("agent_op")', 'm11_ext.get("agent_out")',
            'm11_ext["agent_op"]', 'm11_ext["agent_out"]', 'm11_ext["agent_offset"]',
            'm11_ext["agent_last"]', 'm11_ext.get("agent_last")',
            "agent_op is not None", "agent_out is not None",
            "root_gen", 'out.get("_root_gen")', 'out.get("_root")',
            'picked.get("root") or m11_ext["root"]', "run_root",
            'if key == "tab":', 'is_control_key(key, "enter")', 'if kl == "e":', 'if kl == "g":',
            "start_m11_agent(picked.get(\"agent\")", "m11_agent_done, m11_agent_results[:]",
        ):
            self.assertIn(needle, src, needle)
        # 모달·오버레이 문구
        self.assertIn("에이전트[{op.get('agent') or ''}]에 보내기", src)
        self.assertIn("보낼 항목이 없습니다.", src)
        self.assertIn("에이전트 실행 중:", src)
        self.assertIn("에이전트 결과가 없습니다.", src)
        self.assertIn("에이전트 결과를 버렸습니다(루트 변경)", src)

    def test_agent_overlay_render_and_menu(self):
        listing = {
            "display_path": "Path /repo/", "volume": "Volume [ROOT]", "sort": "name",
            "counts": {"files": 1, "dirs": 0, "bytes_text": "5", "free_text": "1K"},
            "entries": [{"name": "a.txt", "ext": "TXT", "size_text": "5", "time": "27-01-01 00:00",
                         "is_dir": False, "is_up": False, "rel": "a.txt"}],
        }
        self.assertIn(("e", "에이전트"), tui_m11.M11_MENU_ITEMS)
        self.assertEqual(tui_m11.M11_AGENT_MENU_ITEMS,
                         (("Esc", "닫기"), ("↑↓/jk", "스크롤"), ("PgUp/PgDn", "페이지")))
        self.assertEqual(tui_m11.M11_AGENT_OP_MENU_ITEMS,
                         (("Enter", "실행"), ("Tab", "에이전트"), ("Esc", "취소")))

        # 하단 바에는 원작 펑션키만 보이고, 전체 단축키(e=에이전트 포함)는 F1 도움말에 있다
        default_frame = tui.render_m11_frame(listing, width=140, height=16, color=False)
        self.assertIn("[F1] 도움말", tui.ANSI_RE.sub("", default_frame))
        help_frame = tui.render_m11_frame(
            listing, width=120, height=16, color=False,
            help_lines=tui_m11.m11_help_lines(110))
        self.assertIn("[e] 에이전트", tui.ANSI_RE.sub("", help_frame))

        agent = {"agent": "devin", "paths": ["docs/a.txt", "a.txt"],
                 "reply": "첫 줄\n둘째 줄", "truncated": True, "line_count": 2,
                 "bytes": 14, "elapsed_ms": 321}
        frame = tui.render_m11_frame(listing, width=100, height=18, color=False,
                                     agent=agent, agent_offset=0)
        lines = frame.split("\n")
        self.assertEqual(len(lines), 18)
        for line in lines:
            self.assertLessEqual(tui._disp_width(line), 100)
        plain = tui.ANSI_RE.sub("", frame)
        self.assertIn("Agent: devin", plain)
        self.assertIn("Paths:2", plain)
        self.assertIn("321ms", plain)
        self.assertIn("Truncated", plain)
        self.assertIn("1 │ 첫 줄", plain)
        self.assertIn("2 │ 둘째 줄", plain)
        self.assertIn("[Esc] 닫기", plain)
        self.assertIn("스크롤", plain)
        # 오버레이가 안내하는 페이지·홈/엔드 키가 터미널 입력 디코더에서 실제 키 이름으로 나온다
        self.assertEqual(tui.WIN_VK_TO_KEY[0x21], "pageup")
        self.assertEqual(tui.WIN_VK_TO_KEY[0x22], "pagedown")
        self.assertEqual(tui.WIN_VK_TO_KEY[0x24], "home")
        self.assertEqual(tui.WIN_VK_TO_KEY[0x23], "end")
        for seq, name in (("[5~", "pageup"), ("[6~", "pagedown"),
                          ("[H", "home"), ("[1~", "home"), ("[F", "end"), ("[4~", "end")):
            self.assertEqual(tui.POSIX_ESC_KEYS[seq], name, seq)

        # 스크롤 오프셋: 긴 답변에서 시작 줄이 offset을 따른다
        long_agent = dict(agent, reply="\n".join("line %d" % i for i in range(1, 41)),
                          line_count=40, truncated=False)
        scrolled = tui.ANSI_RE.sub("", tui.render_m11_frame(
            listing, width=100, height=18, color=False, agent=long_agent, agent_offset=5))
        self.assertIn(" 6 │ line 6", scrolled)
        self.assertNotIn(" 1 │ line 1", scrolled)

        # 오류 오버레이
        err_frame = tui.ANSI_RE.sub("", tui.render_m11_frame(
            listing, width=100, height=18, color=False,
            agent={"agent": "devin", "error": "agent timed out", "paths": ["a.txt"]}))
        self.assertIn("Agent 오류: agent timed out", err_frame)
        self.assertIn("[Esc] 닫기", err_frame)

        # 프롬프트 모달(기존 prompt=·menu_items= 훅 재사용)
        op_frame = tui.ANSI_RE.sub("", tui.render_m11_frame(
            listing, width=120, height=16, color=False,
            prompt="에이전트[devin]에 보내기(1개): 설명해 줘▏ (Tab 에이전트 · Enter 실행 · Esc 취소)",
            menu_items=tui_m11.M11_AGENT_OP_MENU_ITEMS))
        self.assertIn("에이전트[devin]에 보내기(1개)", op_frame)
        self.assertIn("[Enter] 실행", op_frame)
        self.assertIn("[Tab] 에이전트", op_frame)
        self.assertIn("[Esc] 취소", op_frame)

    def test_web_page_js_css_and_server_wiring(self):
        page = tui_page.build_page_source()
        for needle in ('id="m11AgentOp"', 'id="m11AgSel"', 'id="m11AgPrompt"',
                       'id="m11AgSend"', 'id="m11AgCancel"', 'id="m11AgMsg"',
                       'id="m11AgTargets"', 'id="m11Agent"', 'id="m11AgOutBody"',
                       'id="m11AgOutTitle"', 'id="m11AgOutClose"', 'id="m11AgentBtn"',
                       'id="m11AgentBadge"', ">AGENT<", "에이전트에 보내기"):
            self.assertIn(needle, page, needle)
        js = (HERE / "web" / "page_m11.js").read_text(encoding="utf-8")
        for needle in (
            "function m11LoadAgents", "function m11OpenAgentOp", "function m11CloseAgentOp",
            "function m11SubmitAgent", "function m11OpenAgentOut", "function m11CloseAgentOut",
            "function m11AgentScroll", "'/api/m11/agents'", "'/api/m11/agent'",
            "k === 'e' || k === 'E' || k === 'F9'", "k === 'g' || k === 'G'",
            "m11.agentOp", "m11.agentOut", "m11.agentOpen", "m11.agentOut = null",
            "maxPaths", "maxPrompt", "[...prompt].length", "op.running", "gen !== m11.rootGen",
            "m11.agentOp !== op", "m11.agentOp === op", "e.isComposing",
            "e/F9</span>=Agent", "g</span>=결과",
            "m11AgPrompt", "m11AgSend", "m11AgCancel", "m11AgOutClose",
        ):
            self.assertIn(needle, js, needle)
        css = (HERE / "web" / "page.css").read_text(encoding="utf-8")
        self.assertIn("#m11AgentOp {", css)
        self.assertIn("#m11Agent {", css)
        server = (HERE / "monitor-server.py").read_text(encoding="utf-8")
        for needle in ("M11_AGENT_ROUTES", '"/api/m11/agent"', 'parsed.path == "/api/m11/agents"',
                       "tui_page.m11_agents_payload", "tui_page.m11_agent_payload",
                       "m11 agent via web"):
            self.assertIn(needle, server, needle)
        post_block = server[server.index("if parsed.path in M11_AGENT_ROUTES:"):][:900]
        self.assertIn("self._origin_ok()", post_block)
        self.assertIn("self.authenticated(query)", post_block)
        self.assertIn("tui_page.m11_agent_payload(body, root=repo_root)", post_block)
        self.assertNotIn("self.read_allowed(query)", post_block)
        self.assertLess(post_block.index("self._origin_ok()"),
                        post_block.index("self.authenticated(query)"))
        get_block = server[server.index('parsed.path == "/api/m11/agents"'):][:600]
        self.assertIn("self.read_allowed(query)", get_block)
        self.assertIn("tui_page.m11_agents_payload(query, root=repo_root)", get_block)
        ss = _ss(tui_page.page_html(8777))
        self.assertEqual(ss["m11"]["agent"],
                         {"maxPaths": 20, "maxPrompt": 2000, "timeoutSeconds": 120})


if __name__ == "__main__":
    unittest.main()
