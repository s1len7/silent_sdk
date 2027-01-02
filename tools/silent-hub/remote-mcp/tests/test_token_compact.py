"""remote-mcp 토큰 경량화(기본 compact ON·verbose 원본)·도구 그룹 필터 계약 테스트."""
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
REAL_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.json"
SPEC = importlib.util.spec_from_file_location("remote_mcp_server_token_compact", SERVER_PATH)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)

TOKEN = "test-compact-token"  # secret-ok

MUSE_STATUS_SCRIPT = """
import json
payload = {
    "ok": True,
    "installed": True,
    "package_name": "Facebook.Muse_2026.100.200.0_x64__8wekyb3d8bbwe",
    "running": True,
    "process_name": "Muse",
    "pid": 4242,
    "window_title": "Muse",
    "element_count": 128,
    "child_windows": [{"class": "Chrome_WidgetWin_1", "title": "Muse"}],
    "quota_limited": False,
    "has_input": True,
    "has_send_button": True,
    "send_button_enabled": True,
    "window_minimized": False,
    "login_screen": False,
    "login_state": "none",
    "can_send": True,
    "focus_before": "656123",
    "focus_after": "656123",
    "room_state": "main",
}
print(json.dumps(payload))
"""

MUSE_READ_SCRIPT = """
import json
import sys
count = 20
if "--count" in sys.argv:
    count = int(sys.argv[sys.argv.index("--count") + 1])
messages = ["msg-%03d " % i + "x" * 260 for i in range(count)]
print(json.dumps({
    "ok": True,
    "running": True,
    "room_state": "main",
    "focus_before": "111",
    "focus_after": "111",
    "messages": messages,
}))
"""

FAIL_ACTION_SCRIPT = """
import sys
print("fail-detail-line: disk full", file=sys.stderr)
print("partial stdout")
sys.exit(3)
"""

WARN_OK_SCRIPT = """
import sys
print("warning: slow response", file=sys.stderr)
print("plain-ok")
"""

WORKER_BENIGN_STDERR = (
    "2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker start profile=muse action=status\r\n"
    "2027-01-02 00:08:07.465 [silent_sdk][control-chat-ui] worker done profile=muse action=status ok=True\r\n"
)

WORKER_LOG_STATUS_SCRIPT = """
import json
import sys
print(json.dumps({
    "ok": True,
    "focus_stolen": False,
    "send_button_enabled": False,
    "running": True,
    "pid": 23108,
    "process_name": "Muse.Root",
    "quota_limited": False,
    "can_send": True,
    "login_screen": False,
    "has_send_button": False,
    "room_expected": "main",
    "installed": True,
    "window_minimized": False,
    "login_state": "none",
    "has_input": True,
    "room_mismatch": False,
    "room_state": "main",
    "profile": "muse",
    "window_title": "Muse",
}))
sys.stderr.buffer.write(
    b"2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker start profile=muse action=status\\r\\n"
    b"2027-01-02 00:08:07.465 [silent_sdk][control-chat-ui] worker done profile=muse action=status ok=True\\r\\n"
)
sys.stderr.buffer.flush()
"""

WORKER_MIXED_WARN_SCRIPT = """
import json
import sys
print(json.dumps({"ok": True, "running": True, "room_state": "main"}))
sys.stderr.buffer.write(
    b"2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker start profile=muse action=status\\r\\n"
    b"warning: slow response\\n"
    b"2027-01-02 00:08:07.465 [silent_sdk][control-chat-ui] worker done profile=muse action=status ok=True\\r\\n"
)
sys.stderr.buffer.flush()
"""

WORKER_DONE_FALSE_SCRIPT = """
import json
import sys
print(json.dumps({"ok": True, "running": True, "room_state": "main"}))
sys.stderr.buffer.write(
    b"2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker start profile=muse action=status\\r\\n"
    b"2027-01-02 00:08:07.465 [silent_sdk][control-chat-ui] worker done profile=muse action=status ok=False\\r\\n"
)
sys.stderr.buffer.flush()
"""


def _write_script(directory: Path, name: str, source: str) -> str:
    path = directory / name
    path.write_text(source, encoding="utf-8")
    return str(path)


class _ServerHarness(unittest.TestCase):
    def _start_server(self, config: dict) -> None:
        handler = mod.make_handler(
            config,
            TOKEN,
            self.dir / "audit.jsonl",
            chat_state_path=self.dir / "chat_session.json",
            hermes_state_path=self.dir / "hermes_session.json",
            caption_base_dir=self.dir / "tray",
            caption_spawn=lambda: None,
        )
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)
        self.host, self.port = self.httpd.server_address[:2]

    def _stop_server(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _post(self, path: str, body: dict) -> tuple[int, dict, int]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=15)
        try:
            raw = json.dumps(body).encode("utf-8")
            conn.request(
                "POST",
                path,
                body=raw,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {TOKEN}",
                },
            )
            resp = conn.getresponse()
            data = resp.read()
            return resp.status, json.loads(data.decode("utf-8")), len(data)
        finally:
            conn.close()

    def _tools_list(self, path: str = "/mcp") -> list[str]:
        code, data, _ = self._post(
            path, {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
        )
        self.assertEqual(code, 200)
        return [tool["name"] for tool in data["result"]["tools"]]

    def _call(
        self,
        path: str,
        name: str,
        arguments: dict | None = None,
        extra_params: dict | None = None,
    ) -> tuple[dict, int]:
        params: dict = {"name": name}
        if arguments is not None:
            params["arguments"] = arguments
        if extra_params:
            params.update(extra_params)
        code, data, raw_len = self._post(
            path, {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": params}
        )
        self.assertEqual(code, 200)
        return data["result"], raw_len


class RemoteMcpTokenCompactTest(_ServerHarness):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        status = _write_script(self.dir, "muse_status.py", MUSE_STATUS_SCRIPT)
        read = _write_script(self.dir, "muse_read.py", MUSE_READ_SCRIPT)
        fail = _write_script(self.dir, "fail_action.py", FAIL_ACTION_SCRIPT)
        warn = _write_script(self.dir, "warn_ok.py", WARN_OK_SCRIPT)
        worker_status = _write_script(self.dir, "worker_status.py", WORKER_LOG_STATUS_SCRIPT)
        worker_mixed = _write_script(self.dir, "worker_mixed_warn.py", WORKER_MIXED_WARN_SCRIPT)
        worker_done_false = _write_script(self.dir, "worker_done_false.py", WORKER_DONE_FALSE_SCRIPT)
        config = {
            "timeout_sec": 10,
            "max_output_bytes": 65536,
            "actions": {
                "muse-status": {"cmd": [sys.executable, status]},
                "muse-read": {
                    "cmd": [sys.executable, read],
                    "args": {"count": {"type": "integer", "flag": "--count", "min": 1, "max": 50}},
                },
                "fail-action": {"cmd": [sys.executable, fail]},
                "warn-ok": {"cmd": [sys.executable, warn]},
                "worker-status": {"cmd": [sys.executable, worker_status]},
                "worker-warn-mixed": {"cmd": [sys.executable, worker_mixed]},
                "worker-done-false": {"cmd": [sys.executable, worker_done_false]},
                "git-status": {"cmd": [sys.executable, "-c", "print('## main')"]},
            },
        }
        self._start_server(config)

    def test_default_call_is_compact_and_verbose_returns_full_payload(self):
        default, _ = self._call("/mcp", "muse_status")
        self.assertIs(default["isError"], False)
        # 기본 응답은 compact: content 한 줄 JSON만, structuredContent 없음
        self.assertEqual(set(default.keys()), {"content", "isError"})
        parsed = json.loads(default["content"][0]["text"])
        self.assertEqual(parsed["ok"], True)
        self.assertEqual(parsed["action"], "muse-status")
        self.assertEqual(parsed["exit_code"], 0)
        self.assertNotIn("elapsed_ms", parsed)
        full, _ = self._call("/mcp?verbose=1", "muse_status")
        self.assertIn("structuredContent", full)
        payload = full["structuredContent"]
        self.assertEqual(payload["ok"], True)
        self.assertEqual(payload["exit_code"], 0)
        self.assertIn("elapsed_ms", payload)
        self.assertIn("stderr", payload)
        self.assertEqual(json.loads(full["content"][0]["text"]), payload)

    def test_default_tools_list_returns_every_tool(self):
        names = self._tools_list("/mcp")
        for expected in ("muse_status", "muse_read", "fail_action", "warn_ok", "git_status"):
            self.assertIn(expected, names)
        self.assertGreater(len(names), 5)

    def test_compact_success_shrinks_and_drops_noisy_fields(self):
        full, full_bytes = self._call("/mcp?verbose=1", "muse_status")
        compact, compact_bytes = self._call("/mcp", "muse_status")
        compat, compat_bytes = self._call("/mcp?compact=1", "muse_status")
        # 기존 compact=1 호환: 기본 compact 응답과 같다
        self.assertEqual(compact, compat)
        self.assertEqual(compact_bytes, compat_bytes)
        self.assertIs(compact["isError"], False)
        # structuredContent 중복 없음
        self.assertNotIn("structuredContent", compact)
        text = compact["content"][0]["text"]
        self.assertNotIn("\n", text)
        parsed = json.loads(text)
        self.assertEqual(parsed["ok"], True)
        self.assertEqual(parsed["action"], "muse-status")
        self.assertEqual(parsed["exit_code"], 0)
        full_stdout = json.loads(full["structuredContent"]["stdout"])
        for essential in ("running", "installed", "can_send", "has_input", "window_title", "room_state"):
            self.assertEqual(parsed[essential], full_stdout[essential])
        for noisy in (
            "stderr",
            "elapsed_ms",
            "focus_before",
            "focus_after",
            "child_windows",
            "package_name",
            "element_count",
            "visible_windows",
        ):
            self.assertNotIn(noisy, parsed)
        # 기본 응답보다 절반 이하로 줄어야 한다.
        self.assertLess(compact_bytes, full_bytes * 0.5)

    def test_compact_success_keeps_non_empty_stderr_warning(self):
        compact, _ = self._call("/mcp?compact=1", "warn_ok")
        parsed = json.loads(compact["content"][0]["text"])
        self.assertEqual(parsed["ok"], True)
        self.assertEqual(parsed["stdout"], "plain-ok\n")
        self.assertIn("warning: slow response", parsed["stderr"])

    def test_compact_success_drops_benign_worker_log_stderr(self):
        full, full_bytes = self._call("/mcp?verbose=1", "worker_status")
        self.assertEqual(full["structuredContent"]["stderr"], WORKER_BENIGN_STDERR)
        compact, compact_bytes = self._call("/mcp", "worker_status")
        self.assertNotIn("structuredContent", compact)
        parsed = json.loads(compact["content"][0]["text"])
        self.assertEqual(parsed["ok"], True)
        self.assertEqual(parsed["action"], "worker-status")
        self.assertNotIn("stderr", parsed)
        self.assertEqual(parsed["running"], True)
        self.assertEqual(parsed["room_state"], "main")
        # 라이브 실측(795 B)과 같은 모양에서 stderr 2줄이 빠져 600 B 미만으로 줄어든다.
        self.assertLess(compact_bytes, 600)
        self.assertLess(compact_bytes, full_bytes * 0.4)

    def test_compact_keeps_stderr_when_warning_line_mixed_with_worker_log(self):
        full, _ = self._call("/mcp?verbose=1", "worker_warn_mixed")
        compact, _ = self._call("/mcp", "worker_warn_mixed")
        parsed = json.loads(compact["content"][0]["text"])
        self.assertIn("warning: slow response", parsed["stderr"])
        self.assertEqual(parsed["stderr"], full["structuredContent"]["stderr"])

    def test_compact_keeps_stderr_when_worker_done_ok_false(self):
        full, _ = self._call("/mcp?verbose=1", "worker_done_false")
        compact, _ = self._call("/mcp", "worker_done_false")
        parsed = json.loads(compact["content"][0]["text"])
        self.assertIn("worker done profile=muse action=status ok=False", parsed["stderr"])
        self.assertEqual(parsed["stderr"], full["structuredContent"]["stderr"])

    def test_verbose_keeps_benign_worker_log_stderr_while_default_drops_it(self):
        default, _ = self._call("/mcp", "worker_status")
        self.assertNotIn("stderr", json.loads(default["content"][0]["text"]))
        verbose, _ = self._call("/mcp?verbose=1", "worker_status")
        self.assertIn("structuredContent", verbose)
        self.assertEqual(verbose["structuredContent"]["stderr"], WORKER_BENIGN_STDERR)
        compat_verbose, _ = self._call("/mcp?compact=1&verbose=1", "worker_status")
        self.assertIn("structuredContent", compat_verbose)
        self.assertEqual(compat_verbose["structuredContent"]["stderr"], WORKER_BENIGN_STDERR)

    def test_is_benign_worker_stderr_strict_matching(self):
        self.assertTrue(mod.is_benign_worker_stderr(WORKER_BENIGN_STDERR))
        for bad in (
            "",
            "   \n",
            "worker start profile=muse action=status\n",
            "2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker start profile=muse action=status extra\n",
            "2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker done profile=muse action=status ok=False\n",
            "2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker timeout profile=muse action=status\n",
            WORKER_BENIGN_STDERR + "warning: slow response\n",
        ):
            self.assertFalse(mod.is_benign_worker_stderr(bad), msg=bad)

    def test_compact_failure_returns_full_stderr_and_structured_content(self):
        for path in ("/mcp", "/mcp?compact=1"):
            with self.subTest(path=path):
                result, _ = self._call(path, "fail_action")
                self.assertIs(result["isError"], True)
                self.assertIn("structuredContent", result)
                payload = result["structuredContent"]
                self.assertIs(payload["ok"], False)
                self.assertEqual(payload["exit_code"], 3)
                self.assertIn("fail-detail-line: disk full", payload["stderr"])
                self.assertIn("elapsed_ms", payload)
                self.assertIn("fail-detail-line: disk full", result["content"][0]["text"])
                self.assertEqual(json.loads(result["content"][0]["text"]), payload)

    def test_compact_verbose_override_returns_full_payload(self):
        for path, extra in (
            ("/mcp?compact=1&verbose=1", None),
            ("/mcp?compact=1", {"verbose": True}),
            ("/mcp?compact=1", {"_meta": {"verbose": True}}),
        ):
            result, _ = self._call(path, "muse_status", extra_params=extra)
            self.assertIn("structuredContent", result, msg=f"{path} {extra}")
            self.assertIn("elapsed_ms", result["structuredContent"])
            self.assertIn("focus_before", result["structuredContent"]["stdout"])

    def test_compact_request_argument_works_without_query_param(self):
        default, _ = self._call("/mcp", "muse_status")
        self.assertNotIn("structuredContent", default)
        result, _ = self._call("/mcp", "muse_status", arguments={"compact": True})
        self.assertEqual(result, default)
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["action"], "muse-status")
        self.assertNotIn("element_count", parsed)
        for extra in ({"verbose": True}, {"_meta": {"verbose": True}}):
            with self.subTest(extra=extra):
                full, _ = self._call("/mcp", "muse_status", extra_params=extra)
                self.assertIn("structuredContent", full)
                self.assertIn("elapsed_ms", full["structuredContent"])
        full_arg, _ = self._call("/mcp", "muse_status", arguments={"verbose": True})
        self.assertIn("structuredContent", full_arg)
        self.assertIn("focus_before", full_arg["structuredContent"]["stdout"])

    def test_compact_argument_and_count_arg_are_not_rejected(self):
        result, _ = self._call("/mcp", "muse_read", arguments={"count": 3, "compact": True})
        self.assertIs(result["isError"], False)
        self.assertNotIn("structuredContent", result)
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["ok"], True)
        self.assertEqual(len(parsed["messages"]), 3)

    def test_compact_false_argument_opts_out_to_full_payload(self):
        result, _ = self._call("/mcp", "muse_status", arguments={"compact": False})
        self.assertIn("structuredContent", result)
        self.assertEqual(json.loads(result["content"][0]["text"]), result["structuredContent"])
        query_opt_out, _ = self._call("/mcp?compact=false", "muse_status")
        self.assertIn("structuredContent", query_opt_out)

    def test_muse_read_compact_trims_oldest_and_keeps_newest_tail(self):
        compact, _ = self._call("/mcp", "muse_read", arguments={"count": 20})
        text = compact["content"][0]["text"]
        parsed = json.loads(text)
        self.assertEqual(parsed["ok"], True)
        self.assertIn("truncated", parsed)
        self.assertTrue(parsed["truncated"].startswith("[truncated "))
        self.assertIn("msg-019", parsed["messages"][-1])
        self.assertNotIn("msg-000", text)
        self.assertLessEqual(len(text), mod.COMPACT_MUSE_READ_MAX_CHARS + 1500)

        full, _ = self._call("/mcp?verbose=1", "muse_read", arguments={"count": 20})
        stdout_json = json.loads(full["structuredContent"]["stdout"])
        self.assertEqual(len(stdout_json["messages"]), 20)
        self.assertIn("focus_before", stdout_json)

    def test_trim_text_tail_keeps_newest_tail_with_marker(self):
        trimmed = mod._trim_text_tail("a" * 90 + "TAIL", 4)
        self.assertTrue(trimmed.startswith("[truncated 90 chars from start]\n"))
        self.assertTrue(trimmed.endswith("TAIL"))
        self.assertEqual(mod._trim_text_tail("short", 100), "short")

    def test_group_filter_does_not_block_tool_calls(self):
        result, _ = self._call("/mcp?group=core", "muse_status")
        self.assertIs(result["isError"], False)
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["action"], "muse-status")
        full, _ = self._call("/mcp?group=core&verbose=1", "muse_status")
        self.assertIn("structuredContent", full)

    def test_chat_tool_failure_stays_full_in_compact_mode(self):
        result, _ = self._call(
            "/mcp?compact=1",
            "pickle_chat_read",
            arguments={"session_id": "no-such-session"},
        )
        self.assertIs(result["isError"], True)
        self.assertIn("structuredContent", result)
        self.assertEqual(result["structuredContent"]["error"], "session_not_found")


class RemoteMcpRealInventoryGroupTest(_ServerHarness):
    MUSE = {
        "muse_status",
        "muse_inspect",
        "muse_read",
        "muse_send",
        "muse_list_rooms",
        "muse_select_room",
        "muse_cli",
        "status",
        "git_status",
        "git_pull",
    }
    CORE = {
        "status",
        "git_status",
        "git_pull",
        "relay_health",
        "bridge_restart",
        "batch_status",
        "hub_status",
        "webhook_status",
        "git_log_short",
        "tailscale_status",
        "ports_check",
    }
    CHAT = {
        "kakao_list_rooms",
        "kakao_send",
        "pickle_chat_open",
        "pickle_chat_send",
        "pickle_chat_read",
        "pickle_chat_close",
        "agent_chat_open",
        "agent_chat_send",
        "agent_chat_read",
        "agent_chat_close",
        "hermes_chat_open",
        "hermes_chat_send",
        "hermes_chat_read",
        "hermes_chat_close",
        "discord_status",
        "peerchat_status",
    }

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self._start_server(mod.load_config(REAL_CONFIG_PATH))

    def test_default_inventory_has_all_existing_tools(self):
        names = self._tools_list("/mcp")
        self.assertEqual(len(names), 41)
        self.assertEqual(len(set(names)), 41)
        self.assertTrue(self.MUSE <= set(names))
        self.assertTrue(self.CORE <= set(names))
        self.assertTrue(self.CHAT <= set(names))
        for new_tool in (
            "batch_status",
            "hub_status",
            "webhook_status",
            "git_log_short",
            "tailscale_status",
            "ports_check",
        ):
            self.assertIn(new_tool, names)

    def test_group_filters_match_real_inventory(self):
        self.assertEqual(set(self._tools_list("/mcp?group=muse")), self.MUSE)
        self.assertEqual(set(self._tools_list("/mcp?group=core")), self.CORE)
        self.assertEqual(set(self._tools_list("/mcp?group=chat")), self.CHAT)
        self.assertEqual(set(self._tools_list("/mcp?group=MUSE")), self.MUSE)

    def test_unknown_or_empty_group_falls_back_to_all_tools(self):
        all_names = set(self._tools_list("/mcp"))
        for path in ("/mcp?group=unknown", "/mcp?group=", "/mcp?group=%20"):
            self.assertEqual(set(self._tools_list(path)), all_names, msg=path)


if __name__ == "__main__":
    unittest.main()
