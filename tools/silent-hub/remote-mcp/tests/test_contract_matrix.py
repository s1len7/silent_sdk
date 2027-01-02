"""remote-mcp MCP 계약 매트릭스: 기본 compact(/mcp) vs 전체(?verbose=1) vs ?group=muse|core|chat.

- 기본 응답은 compact(한 줄 content JSON만, structuredContent 없음, 디버그 필드 제거, 전체보다 작음)
- 전체 응답(?verbose=1 또는 compact=false 옵트아웃)은 content + structuredContent + 전체 stderr·필드
- 실패(exit_code != 0, 400 인자 오류, 504 타임아웃, stdout JSON ok:false)와 verbose는
  전체 응답·전체 stderr를 그대로 보존
- compact 성공 응답에는 공통 4,000자 꼬리 상한(목록은 오래된 행부터, 긴 문자열은 머리 잘라 최신 꼬리)을 적용
- control-chat-ui 워커의 정상 start/done 정보 로그만 성공 compact에서 생략(PR #71)
- 실제 config.json 인벤토리의 도구 수와 그룹별 바이트 감소 불변식
- 세션형 도구(chat/agent) compact 경로와 agent_chat_enabled 게이팅
- MCP 프로토콜/HTTP 표면(initialize, notifications, 오류 코드, /run, 감사 로그)
"""
import http.client
import importlib.util
import json
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

SERVER_PATH = Path(__file__).resolve().parents[1] / "server.py"
REAL_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.json"
SPEC = importlib.util.spec_from_file_location("remote_mcp_server_contract_matrix", SERVER_PATH)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)

TOKEN = "test-contract-matrix-token"  # secret-ok

WORKER_BENIGN_CRLF = (
    "2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker start profile=muse action=status\\r\\n"
    "2027-01-02 00:08:07.465 [silent_sdk][control-chat-ui] worker done profile=muse action=status ok=True\\r\\n"
)
WORKER_BENIGN_STDERR = WORKER_BENIGN_CRLF.replace("\\r\\n", "\r\n")

STATUS_SCRIPT = """
import json
payload = {
    "ok": True, "installed": True, "running": True, "pid": 4242,
    "window_title": "Muse", "element_count": 128,
    "focus_before": "656123", "focus_after": "656123",
    "room_state": "main", "can_send": True, "has_input": True,
    "child_windows": [{"class": "Chrome_WidgetWin_1", "title": "Muse"}],
    "package_name": "Facebook.Muse_2026.100.200.0_x64__8wekyb3d8bbwe",
    "visible_windows": ["Muse"],
}
print(json.dumps(payload))
"""

WORKER_STATUS_SCRIPT = """
import json
import sys
print(json.dumps({"ok": True, "running": True, "room_state": "main",
                  "focus_before": "111", "element_count": 3}))
sys.stderr.buffer.write(
    b"2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker start profile=muse action=status\\r\\n"
    b"2027-01-02 00:08:07.465 [silent_sdk][control-chat-ui] worker done profile=muse action=status ok=True\\r\\n"
)
sys.stderr.buffer.flush()
"""

MUSE_READ_SCRIPT = """
import json
import sys
count = 20
if "--count" in sys.argv:
    count = int(sys.argv[sys.argv.index("--count") + 1])
messages = ["msg-%03d " % i + "x" * 260 for i in range(count)]
print(json.dumps({"ok": True, "running": True, "room_state": "main",
                  "focus_before": "111", "focus_after": "111",
                  "messages": messages}))
"""

WARN_OK_SCRIPT = """
import sys
print("warning: slow response", file=sys.stderr)
print("plain-ok")
"""

ECHO_ARG_SCRIPT = """
import json
import sys
print(json.dumps({"ok": True, "argv": sys.argv[1:]}))
"""

NEED_ARG_SCRIPT = """
import json
import sys
name = sys.argv[sys.argv.index("--name") + 1]
print(json.dumps({"ok": True, "name": name}))
"""

FAIL_WORKER_SCRIPT = """
import sys
print("partial stdout")
sys.stderr.buffer.write(
    b"2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker start profile=muse action=status\\r\\n"
    b"2027-01-02 00:08:07.465 [silent_sdk][control-chat-ui] worker done profile=muse action=status ok=True\\r\\n"
)
sys.stderr.buffer.flush()
sys.exit(2)
"""

STDOUT_FAIL_SCRIPT = """
import json
import sys
print(json.dumps({"ok": False, "error": "muse not running", "running": False}))
print("warning: window missing", file=sys.stderr)
"""

PLAIN_LONG_SCRIPT = """
print("z" * 6000)
"""

LONG_STDERR_SCRIPT = """
import json
import sys
print(json.dumps({"ok": True, "running": True}))
sys.stderr.write("e" * 5000 + "ERR-END\\n")
"""

LOG_JSON_SCRIPT = """
import json
print(json.dumps({"ok": True, "running": True, "logs": "L" * 5000 + "LOG-END"}))
"""

SLOW_SCRIPT = """
import time
time.sleep(5)
print("too late")
"""


def _write_script(directory: Path, name: str, source: str) -> str:
    path = directory / name
    path.write_text(source, encoding="utf-8")
    return str(path)


class _HttpHarness(unittest.TestCase):
    """테스트마다 127.0.0.1 임의 포트에 remote-mcp 핸들러 하나를 띄운다."""

    def _start_server(self, config: dict, *, config_path: Path | None = None) -> None:
        self.audit_path = self.dir / "audit.jsonl"
        handler = mod.make_handler(
            config,
            TOKEN,
            self.audit_path,
            config_path=config_path,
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
        if getattr(self, "httpd", None) is None:
            return
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
        self.httpd = None

    def _request(self, method: str, path: str, body=None, *, token: str | None = TOKEN,
                 headers: dict | None = None) -> tuple[int, bytes, dict]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=20)
        try:
            raw = body if isinstance(body, bytes) else (None if body is None else json.dumps(body).encode("utf-8"))
            hdrs = {}
            if raw is not None:
                hdrs["Content-Type"] = "application/json"
            if token is not None:
                hdrs["Authorization"] = f"Bearer {token}"
            hdrs.update(headers or {})
            conn.request(method, path, body=raw, headers=hdrs)
            resp = conn.getresponse()
            data = resp.read()
            return resp.status, data, {k.lower(): v for k, v in resp.getheaders()}
        finally:
            conn.close()

    def _rpc(self, path: str, method: str, params: dict | None = None, *,
             req_id=7, headers: dict | None = None) -> tuple[int, dict, int, dict]:
        body = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            body["params"] = params
        status, raw, resp_headers = self._request("POST", path, body, headers=headers)
        return status, json.loads(raw.decode("utf-8")), len(raw), resp_headers

    def _tools_list(self, path: str = "/mcp") -> tuple[list[str], int]:
        status, data, raw_len, _ = self._rpc(path, "tools/list", {})
        self.assertEqual(status, 200)
        return [tool["name"] for tool in data["result"]["tools"]], raw_len

    def _call(self, path: str, name: str, arguments: dict | None = None, *,
              extra_params: dict | None = None, req_id=7) -> tuple[dict, int, int]:
        params: dict = {"name": name}
        if arguments is not None:
            params["arguments"] = arguments
        if extra_params:
            params.update(extra_params)
        status, data, raw_len, _ = self._rpc(path, "tools/call", params, req_id=req_id)
        self.assertEqual(status, 200)
        return data["result"], raw_len, data["id"]


class ContractMatrixTest(_HttpHarness):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        scripts = {
            "muse-status": STATUS_SCRIPT,
            "worker-status": WORKER_STATUS_SCRIPT,
            "muse-read": MUSE_READ_SCRIPT,
            "warn-ok": WARN_OK_SCRIPT,
            "echo-arg": ECHO_ARG_SCRIPT,
            "need-arg": NEED_ARG_SCRIPT,
            "fail-worker": FAIL_WORKER_SCRIPT,
            "stdout-fail": STDOUT_FAIL_SCRIPT,
            "plain-long": PLAIN_LONG_SCRIPT,
            "long-stderr": LONG_STDERR_SCRIPT,
            "log-json": LOG_JSON_SCRIPT,
            "slow": SLOW_SCRIPT,
        }
        paths = {name: _write_script(self.dir, name + ".py", src) for name, src in scripts.items()}
        config = {
            "timeout_sec": 10,
            "max_output_bytes": 65536,
            "actions": {
                "muse-status": {"cmd": [sys.executable, paths["muse-status"]]},
                "worker-status": {"cmd": [sys.executable, paths["worker-status"]]},
                "muse-read": {
                    "cmd": [sys.executable, paths["muse-read"]],
                    "args": {"count": {"type": "integer", "flag": "--count", "min": 1, "max": 50}},
                },
                "warn-ok": {"cmd": [sys.executable, paths["warn-ok"]]},
                "echo-arg": {
                    "cmd": [sys.executable, paths["echo-arg"]],
                    "args": {
                        "verbose": {"type": "string", "flag": "--verbose"},
                        "compact": {"type": "string", "flag": "--compact"},
                        "tag": {"type": "string", "flag": "--tag"},
                    },
                },
                "need-arg": {
                    "cmd": [sys.executable, paths["need-arg"]],
                    "args": {"name": {"type": "string", "flag": "--name", "required": True}},
                },
                "fail-worker": {"cmd": [sys.executable, paths["fail-worker"]]},
                "stdout-fail": {"cmd": [sys.executable, paths["stdout-fail"]]},
                "plain-long": {"cmd": [sys.executable, paths["plain-long"]]},
                "long-stderr": {"cmd": [sys.executable, paths["long-stderr"]]},
                "log-json": {"cmd": [sys.executable, paths["log-json"]]},
                "slow": {"cmd": [sys.executable, paths["slow"]], "timeout_sec": 1},
            },
        }
        self._start_server(config)

    # --- 성공 경로: 기본 vs compact 바이트·구조 계약 ---

    def test_default_vs_compact_byte_size_matrix(self):
        cases = [
            ("muse_status", None, "muse-status"),
            ("worker_status", None, "worker-status"),
            ("warn_ok", None, "warn-ok"),
            ("muse_read", {"count": 5}, "muse-read"),
            ("plain_long", None, "plain-long"),
            ("echo_arg", {"tag": "x"}, "echo-arg"),
        ]
        total_full = 0
        total_compact = 0
        for tool, args, action in cases:
            with self.subTest(tool=tool):
                full, full_bytes, _ = self._call("/mcp?verbose=1", tool, args)
                compact, compact_bytes, _ = self._call("/mcp", tool, args)
                compat, compat_bytes, _ = self._call("/mcp?compact=1", tool, args)
                # 기존 compact=1 호환: 기본 compact 응답과 같다
                self.assertEqual(compact, compat)
                self.assertEqual(compact_bytes, compat_bytes)
                # 전체 응답: content와 structuredContent가 같은 payload의 두 사본
                self.assertIn("structuredContent", full)
                self.assertEqual(json.loads(full["content"][0]["text"]), full["structuredContent"])
                self.assertIs(full["isError"], False)
                # 기본(compact) 성공 응답: content 한 줄 JSON만, structuredContent 없음
                self.assertEqual(set(compact.keys()), {"content", "isError"})
                self.assertEqual(len(compact["content"]), 1)
                self.assertEqual(compact["content"][0]["type"], "text")
                text = compact["content"][0]["text"]
                self.assertNotIn("\n", text)
                parsed = json.loads(text)
                self.assertEqual(parsed["ok"], True)
                self.assertEqual(parsed["action"], action)
                self.assertEqual(parsed["exit_code"], 0)
                self.assertNotIn("elapsed_ms", parsed)
                self.assertLess(compact_bytes, full_bytes)
                total_full += full_bytes
                total_compact += compact_bytes
        self.assertLess(total_compact, total_full * 0.75)

    def test_compact_only_drops_debug_fields_and_keeps_essential_values(self):
        full, _, _ = self._call("/mcp?verbose=1", "muse_status")
        compact, _, _ = self._call("/mcp", "muse_status")
        full_stdout = json.loads(full["structuredContent"]["stdout"])
        parsed = json.loads(compact["content"][0]["text"])
        # compact 최상위 키는 {ok, action, exit_code} + stdout JSON 필드에서 디버그 필드를 뺀 것
        expected_keys = {"ok", "action", "exit_code"} | (
            set(full_stdout) - mod.COMPACT_STRIP_FIELDS
        )
        self.assertEqual(set(parsed), expected_keys)
        for key, value in full_stdout.items():
            if key in mod.COMPACT_STRIP_FIELDS:
                self.assertNotIn(key, parsed)
            else:
                self.assertEqual(parsed[key], value, key)
        self.assertEqual(
            mod.COMPACT_STRIP_FIELDS & set(full_stdout),
            {"focus_before", "focus_after", "child_windows", "package_name",
             "element_count", "visible_windows"},
        )

    def test_apply_compact_tail_limit_common_helper(self):
        self.assertEqual(mod.COMPACT_MUSE_READ_MAX_CHARS, 4000)
        self.assertEqual(mod.COMPACT_TAIL_MAX_CHARS, 4000)
        # max_chars<=0이면 아무 변형 없음, dict가 아니면 그대로
        payload = {"ok": True, "logs": "x" * 5000}
        self.assertIs(mod.apply_compact_tail_limit(payload, 0), payload)
        self.assertEqual(payload["logs"], "x" * 5000)
        self.assertIsNone(mod.apply_compact_tail_limit(None, 4000))  # type: ignore[arg-type]
        # 목록이 있으면 오래된 행부터 버리고, 남은 긴 문자열도 꼬리만 남긴다
        rows_payload = {
            "ok": True,
            "messages": ["m%02d " % i + "x" * 300 for i in range(30)],
            "note": "n" * 5000,
        }
        trimmed = mod.apply_compact_tail_limit(rows_payload, 2000)
        self.assertIn("truncated", trimmed)
        self.assertIn("m29", trimmed["messages"][-1])
        self.assertNotIn("m00", json.dumps(trimmed))
        self.assertTrue(trimmed["note"].startswith("[truncated "))
        self.assertTrue(trimmed["note"].endswith("n" * 100))
        # hub-status의 errors 목록도 같은 상한을 넘으면 오래된 줄부터 버리고 최신 꼬리를 남긴다
        errors_payload = {
            "ok": True,
            "running": True,
            "errors": ["[app.log] line-%02d " % i + "x" * 200 for i in range(20)],
        }
        trimmed_errors = mod.apply_compact_tail_limit(errors_payload, 1000)
        self.assertLessEqual(mod._compact_json_size(trimmed_errors), 1000)
        self.assertTrue(trimmed_errors["truncated"].startswith("[truncated "))
        self.assertIn("line-19", trimmed_errors["errors"][-1])
        self.assertNotIn("line-00", json.dumps(trimmed_errors))
        # 상한 이하 문자열은 그대로 둔다
        short = mod.apply_compact_tail_limit({"ok": True, "stdout": "fine"}, 4000)
        self.assertEqual(short["stdout"], "fine")

    def test_compact_drops_benign_worker_stderr_only_on_success(self):
        full, _, _ = self._call("/mcp?verbose=1", "worker_status")
        self.assertEqual(full["structuredContent"]["stderr"], WORKER_BENIGN_STDERR)
        compact, compact_bytes, _ = self._call("/mcp", "worker_status")
        parsed = json.loads(compact["content"][0]["text"])
        self.assertNotIn("stderr", parsed)
        # 초점·요소 수 같은 디버그 필드도 함께 빠진다
        self.assertNotIn("focus_before", parsed)
        self.assertNotIn("element_count", parsed)
        self.assertEqual(parsed["room_state"], "main")
        self.assertLess(compact_bytes, 450)

    def test_default_compact_trims_long_output_tail_but_verbose_keeps_full(self):
        # 평문 stdout 6000자가 공통 상한(4000자)을 넘으면 최신 꼬리만 남긴다
        compact, compact_bytes, _ = self._call("/mcp", "plain_long")
        self.assertNotIn("structuredContent", compact)
        parsed = json.loads(compact["content"][0]["text"])
        self.assertEqual(parsed["action"], "plain-long")
        self.assertTrue(parsed["stdout"].startswith("[truncated 2001 chars from start]\n"))
        self.assertEqual(parsed["stdout"].split("\n", 1)[1], "z" * 3999 + "\n")
        self.assertLess(compact_bytes, 5000)
        # verbose=true면 상한 없이 원본 전체
        full, _, _ = self._call("/mcp?verbose=1", "plain_long")
        self.assertIn("structuredContent", full)
        self.assertEqual(full["structuredContent"]["stdout"], "z" * 6000 + "\n")
        # compact=false 옵트아웃도 원본 전체
        opt_out, _, _ = self._call("/mcp?compact=false", "plain_long")
        self.assertEqual(opt_out["structuredContent"]["stdout"], "z" * 6000 + "\n")

    def test_default_compact_trims_long_stderr_and_json_log_fields(self):
        compact, _, _ = self._call("/mcp", "long_stderr")
        parsed = json.loads(compact["content"][0]["text"])
        self.assertEqual(parsed["running"], True)
        self.assertTrue(parsed["stderr"].startswith("[truncated 1008 chars from start]\n"))
        self.assertTrue(parsed["stderr"].endswith("ERR-END\n"))
        full, _, _ = self._call("/mcp?verbose=1", "long_stderr")
        self.assertEqual(full["structuredContent"]["stderr"], "e" * 5000 + "ERR-END\n")

        log_json, _, _ = self._call("/mcp", "log_json")
        parsed_log = json.loads(log_json["content"][0]["text"])
        self.assertEqual(parsed_log["running"], True)
        self.assertTrue(parsed_log["logs"].startswith("[truncated 1007 chars from start]\n"))
        self.assertTrue(parsed_log["logs"].endswith("LOG-END"))
        full_log, _, _ = self._call("/mcp?verbose=1", "log_json")
        full_stdout = json.loads(full_log["structuredContent"]["stdout"])
        self.assertEqual(full_stdout["logs"], "L" * 5000 + "LOG-END")

    # --- 실패 경로: 전체 payload·전체 stderr 보존 ---

    def test_failure_with_only_benign_worker_stderr_keeps_full_stderr(self):
        default, _, _ = self._call("/mcp", "fail_worker")
        for path, args in (("/mcp?compact=1", None), ("/mcp", {"compact": True})):
            with self.subTest(path=path, args=args):
                result, _, _ = self._call(path, "fail_worker", args)
                self.assertIs(result["isError"], True)
                self.assertIn("structuredContent", result)
                payload = result["structuredContent"]
                self.assertEqual(payload["ok"], False)
                self.assertEqual(payload["exit_code"], 2)
                self.assertEqual(payload["stderr"], WORKER_BENIGN_STDERR)
                self.assertIn("elapsed_ms", payload)
                self.assertEqual(json.loads(result["content"][0]["text"]), payload)
                strip = lambda p: {k: v for k, v in p.items() if k != "elapsed_ms"}
                self.assertEqual(strip(payload), strip(default["structuredContent"]))

    def test_stdout_ok_false_is_not_compacted(self):
        default, _, _ = self._call("/mcp", "stdout_fail")
        result, _, _ = self._call("/mcp?compact=1", "stdout_fail")
        self.assertEqual(set(result), set(default))
        strip = lambda p: {k: v for k, v in p.items() if k != "elapsed_ms"}
        self.assertEqual(strip(result["structuredContent"]), strip(default["structuredContent"]))
        payload = result["structuredContent"]
        self.assertEqual(payload["ok"], True)  # 프로세스 종료 코드는 0
        self.assertEqual(payload["exit_code"], 0)
        self.assertIn('"ok": false', payload["stdout"])
        self.assertIn("warning: window missing", payload["stderr"])
        self.assertNotIn("action", result)  # compact 최상위 필드가 생기지 않는다
        self.assertIs(mod.compact_action_payload("stdout-fail", payload), None)

    def test_argument_validation_errors_stay_full_in_compact_mode(self):
        cases = [
            (None, "missing_required_argument: name"),
            ({"bogus": 1}, "unknown_arguments: bogus"),
            ({"name": 5}, "invalid_type: name must be string"),
            ({"name": "   "}, "empty_argument: name"),
        ]
        for arguments, expected_error in cases:
            with self.subTest(arguments=arguments):
                result, _, _ = self._call("/mcp?compact=1", "need_arg", arguments)
                self.assertIs(result["isError"], True)
                self.assertIn("structuredContent", result)
                payload = result["structuredContent"]
                self.assertEqual(payload["ok"], False)
                self.assertEqual(payload["error"], expected_error)
                self.assertNotIn("elapsed_ms", payload)
                self.assertEqual(json.loads(result["content"][0]["text"]), payload)

    def test_timeout_payload_stays_full_in_compact_mode(self):
        result, _, _ = self._call("/mcp?compact=1", "slow")
        self.assertIs(result["isError"], True)
        self.assertIn("structuredContent", result)
        payload = result["structuredContent"]
        self.assertEqual(payload["ok"], False)
        self.assertEqual(payload["action"], "slow")
        self.assertEqual(payload["error"], "timeout")
        self.assertIsInstance(payload["elapsed_ms"], int)
        self.assertEqual(json.loads(result["content"][0]["text"]), payload)
        events = [json.loads(line) for line in self.audit_path.read_text(encoding="utf-8").splitlines()]
        self.assertIn("timeout", [e.get("event") for e in events])
        self.assertEqual(next(e for e in events if e.get("event") == "timeout")["action"], "slow")

    # --- verbose / 제어 플래그 계약 ---

    def test_verbose_true_preserves_full_output_in_every_position(self):
        for arguments in ({"verbose": True, "compact": True}, {"verbose": True}):
            with self.subTest(arguments=arguments):
                result, _, _ = self._call("/mcp?compact=1", "worker_status", arguments)
                self.assertIn("structuredContent", result)
                self.assertEqual(result["structuredContent"]["stderr"], WORKER_BENIGN_STDERR)
                self.assertIn("elapsed_ms", result["structuredContent"])
        for extra in ({"verbose": True}, {"_meta": {"verbose": True}}):
            with self.subTest(extra=extra):
                result, _, _ = self._call("/mcp?compact=1", "worker_status", extra_params=extra)
                self.assertIn("structuredContent", result)
                self.assertIn("elapsed_ms", result["structuredContent"])
                self.assertEqual(result["structuredContent"]["stderr"], WORKER_BENIGN_STDERR)
        result, _, _ = self._call("/mcp?compact=1&verbose=yes", "worker_status")
        self.assertIn("structuredContent", result)
        self.assertIn("focus_before", result["structuredContent"]["stdout"])

    def test_verbose_string_true_and_false_do_not_override_compact(self):
        # 문자열 "true"는 불리언 True가 아니므로 verbose가 켜지지 않는다(기본 compact 유지)
        result, _, _ = self._call("/mcp", "muse_status", {"verbose": "true"})
        self.assertNotIn("structuredContent", result)
        self.assertEqual(json.loads(result["content"][0]["text"])["action"], "muse-status")
        # verbose: false는 compact를 막지 않는다
        result, _, _ = self._call("/mcp", "muse_status", {"verbose": False, "compact": True})
        self.assertNotIn("structuredContent", result)
        # verbose=1만 주면 전체 응답(structuredContent + elapsed_ms)
        verbose_only, _, _ = self._call("/mcp?verbose=1", "muse_status")
        self.assertIn("structuredContent", verbose_only)
        self.assertIn("elapsed_ms", verbose_only["structuredContent"])
        # verbose=0은 켜짐으로 보지 않는다(기본 compact 유지)
        result, _, _ = self._call("/mcp?compact=1&verbose=0", "muse_status")
        self.assertNotIn("structuredContent", result)
        # compact=false는 옵트아웃으로 전체 응답을 돌려준다
        opt_out, _, _ = self._call("/mcp", "muse_status", {"compact": False})
        self.assertIn("structuredContent", opt_out)
        self.assertIn("elapsed_ms", opt_out["structuredContent"])

    def test_declared_compact_and_verbose_args_are_passed_to_command(self):
        # action이 verbose/compact 인자를 선언했으면 제어 플래그로 빼앗지 않는다
        result, _, _ = self._call("/mcp", "echo_arg", {"verbose": "loud"})
        self.assertNotIn("structuredContent", result)
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["argv"], ["--verbose", "loud"])
        self.assertEqual(parsed["action"], "echo-arg")

        full, _, _ = self._call("/mcp?verbose=1", "echo_arg", {"compact": "yes"})
        self.assertIn("structuredContent", full)
        self.assertEqual(json.loads(full["structuredContent"]["stdout"])["argv"],
                         ["--compact", "yes"])

        # 선언된 compact 인자에 불리언을 넘기면 제어 플래그로 바꾸지 않고 타입 오류(400)로 거절
        result, _, _ = self._call("/mcp?compact=1", "echo_arg", {"compact": True})
        self.assertIs(result["isError"], True)
        self.assertEqual(result["structuredContent"]["error"],
                         "invalid_type: compact must be string")

    def test_undeclared_control_args_are_consumed_not_forwarded(self):
        compact, _, _ = self._call("/mcp", "need_arg", {"name": "x", "compact": True})
        self.assertNotIn("structuredContent", compact)
        parsed = json.loads(compact["content"][0]["text"])
        self.assertEqual(parsed["name"], "x")
        self.assertNotIn("compact", parsed)

        full, _, _ = self._call("/mcp", "need_arg", {"name": "x", "verbose": True})
        self.assertIn("structuredContent", full)
        self.assertIn("elapsed_ms", full["structuredContent"])

    def test_query_compact_truthy_value_contract(self):
        for value in ("1", "true", "TRUE", "True", "yes", "on", "%201%20"):
            with self.subTest(value=value):
                result, _, _ = self._call(f"/mcp?compact={value}", "muse_status")
                self.assertNotIn("structuredContent", result)
        # 참 값이 아닌 값을 주면 옵트아웃(원본 전체)
        for value in ("0", "false", "off", "no", "2"):
            with self.subTest(value=value):
                result, _, _ = self._call(f"/mcp?compact={value}", "muse_status")
                self.assertIn("structuredContent", result)
        # 빈 값(?compact=)은 파라미터가 없는 것과 같아 기본 compact
        result, _, _ = self._call("/mcp?compact=", "muse_status")
        self.assertNotIn("structuredContent", result)
        # 같은 키가 여러 번 오면 하나라도 참일 때 compact
        result, _, _ = self._call("/mcp?compact=0&compact=1", "muse_status")
        self.assertNotIn("structuredContent", result)
        result, _, _ = self._call("/mcp?compact=0&compact=false", "muse_status")
        self.assertIn("structuredContent", result)
        # 파라미터가 없으면 기본 compact
        default, _, _ = self._call("/mcp", "muse_status")
        self.assertNotIn("structuredContent", default)

    # --- 세션형 도구(chat) compact 경로 ---

    def test_chat_tool_compact_success_strips_fields_and_benign_stderr(self):
        payload = {
            "ok": True,
            "session_id": "s-1",
            "reply": "hello",
            "elapsed_ms": 42,
            "stderr": WORKER_BENIGN_STDERR,
            "structured": {"x": 1},
        }
        with mock.patch.object(mod.chat_session.ChatSessionManager, "call_tool",
                               return_value=payload) as call_tool:
            compact, compact_bytes, _ = self._call(
                "/mcp?compact=1", "pickle_chat_read", {"session_id": "s-1"})
        call_tool.assert_called_once_with("pickle_chat_read", {"session_id": "s-1"})
        self.assertEqual(set(compact.keys()), {"content", "isError"})
        self.assertIs(compact["isError"], False)
        text = compact["content"][0]["text"]
        self.assertNotIn("\n", text)
        parsed = json.loads(text)
        self.assertEqual(parsed, {"ok": True, "session_id": "s-1", "reply": "hello",
                                  "structured": {"x": 1}})
        with mock.patch.object(mod.chat_session.ChatSessionManager, "call_tool",
                               return_value=payload):
            full, full_bytes, _ = self._call("/mcp?verbose=1", "pickle_chat_read", {"session_id": "s-1"})
        self.assertEqual(full["structuredContent"], payload)
        self.assertLess(compact_bytes, full_bytes)

    def test_chat_tool_compact_keeps_warning_stderr(self):
        payload = {"ok": True, "session_id": "s-1", "reply": "hi", "elapsed_ms": 1,
                   "stderr": "warning: slow response\n"}
        with mock.patch.object(mod.chat_session.ChatSessionManager, "call_tool",
                               return_value=payload):
            compact, _, _ = self._call("/mcp?compact=1", "pickle_chat_read",
                                       {"session_id": "s-1"})
        parsed = json.loads(compact["content"][0]["text"])
        self.assertEqual(parsed["stderr"], "warning: slow response\n")
        self.assertNotIn("elapsed_ms", parsed)

    def test_chat_tool_failure_stays_full_even_with_benign_stderr(self):
        payload = {"ok": False, "error": "session_not_found", "elapsed_ms": 3,
                   "stderr": WORKER_BENIGN_STDERR}
        with mock.patch.object(mod.chat_session.ChatSessionManager, "call_tool",
                               return_value=payload):
            result, _, _ = self._call("/mcp?compact=1", "pickle_chat_read",
                                      {"session_id": "s-1"})
        self.assertIs(result["isError"], True)
        self.assertEqual(result["structuredContent"], payload)
        self.assertEqual(json.loads(result["content"][0]["text"]), payload)
        self.assertIs(mod.compact_tool_payload(payload), None)

    def test_chat_tool_control_flags_are_popped_from_arguments(self):
        payload = {"ok": True, "session_id": "s-1", "reply": "hi"}
        with mock.patch.object(mod.chat_session.ChatSessionManager, "call_tool",
                               return_value=payload) as call_tool:
            result, _, _ = self._call("/mcp", "pickle_chat_read",
                                      {"session_id": "s-1", "compact": True})
            call_tool.assert_called_once_with("pickle_chat_read", {"session_id": "s-1"})
            self.assertNotIn("structuredContent", result)

        with mock.patch.object(mod.chat_session.ChatSessionManager, "call_tool",
                               return_value=payload) as call_tool:
            result, _, _ = self._call("/mcp?compact=1", "pickle_chat_read",
                                      {"session_id": "s-1", "verbose": True})
            call_tool.assert_called_once_with("pickle_chat_read", {"session_id": "s-1"})
            self.assertIn("structuredContent", result)

        # 문자열 "true"는 켜짐으로 보지 않고 인자에서도 빼낸다
        with mock.patch.object(mod.chat_session.ChatSessionManager, "call_tool",
                               return_value=payload) as call_tool:
            result, _, _ = self._call("/mcp?compact=1", "pickle_chat_read",
                                      {"session_id": "s-1", "verbose": "true"})
            call_tool.assert_called_once_with("pickle_chat_read", {"session_id": "s-1"})
            self.assertNotIn("structuredContent", result)

    def test_chat_tool_exception_is_structured_not_swallowed(self):
        with mock.patch.object(mod.chat_session.ChatSessionManager, "call_tool",
                               side_effect=RuntimeError("boom")):
            result, _, _ = self._call("/mcp?compact=1", "pickle_chat_read",
                                      {"session_id": "s-1"})
        self.assertIs(result["isError"], True)
        self.assertEqual(result["structuredContent"]["error"], "tool_error: boom")
        self.assertIn("structuredContent", result)


class RealInventoryContractTest(_HttpHarness):
    MUSE = {
        "muse_status", "muse_inspect", "muse_read", "muse_send", "muse_list_rooms",
        "muse_select_room", "muse_cli", "status", "git_status", "git_pull",
    }
    CORE = {
        "status", "git_status", "git_pull", "relay_health", "bridge_restart",
        "batch_status", "hub_status", "webhook_status", "git_log_short",
        "tailscale_status", "ports_check",
    }
    CHAT = {
        "kakao_list_rooms", "kakao_send",
        "pickle_chat_open", "pickle_chat_send", "pickle_chat_read", "pickle_chat_close",
        "agent_chat_open", "agent_chat_send", "agent_chat_read", "agent_chat_close",
        "hermes_chat_open", "hermes_chat_send", "hermes_chat_read", "hermes_chat_close",
        "discord_status", "peerchat_status",
    }
    UNGROUPED = {
        "config_set", "discord_restart", "hermes_version", "open_widget", "ping_popup",
        "test_agent_bridge", "test_discord",
    }

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self._start_server(mod.load_config(REAL_CONFIG_PATH))

    def test_default_inventory_counts_and_tool_shape(self):
        status, data, raw_len, _ = self._rpc("/mcp", "tools/list", {})
        self.assertEqual(status, 200)
        tools = data["result"]["tools"]
        names = [tool["name"] for tool in tools]
        self.assertEqual(len(names), 41)
        self.assertEqual(len(set(names)), 41)
        self.assertEqual(set(names), self.MUSE | self.CORE | self.CHAT | self.UNGROUPED)
        for tool in tools:
            self.assertTrue(tool["name"])
            self.assertTrue(tool["description"])
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertIn("properties", tool["inputSchema"])
            self.assertIs(tool["inputSchema"]["additionalProperties"], False)
        # 액션 도구는 action 이름순으로 먼저 오고 세션 도구가 뒤에 붙는다
        expected_actions = sorted(
            name.replace("-", "_") for name in mod.load_config(REAL_CONFIG_PATH)["actions"])
        self.assertEqual(len(expected_actions), 29)
        self.assertEqual(names[:29], expected_actions)
        self.assertEqual(set(names[29:]), {
            "pickle_chat_open", "pickle_chat_send", "pickle_chat_read", "pickle_chat_close",
            "agent_chat_open", "agent_chat_send", "agent_chat_read", "agent_chat_close",
            "hermes_chat_open", "hermes_chat_send", "hermes_chat_read", "hermes_chat_close",
        })
        self.assertGreater(raw_len, 12000)

    def test_status_probe_actions_use_repo_status_probe(self):
        config = mod.load_config(REAL_CONFIG_PATH)
        self.assertTrue((REAL_CONFIG_PATH.parent / "status_probe.py").is_file())
        for action in (
            "batch-status",
            "hub-status",
            "webhook-status",
            "git-log-short",
            "tailscale-status",
            "ports-check",
        ):
            with self.subTest(action=action):
                spec = config["actions"][action]
                self.assertTrue(spec["description"])
                self.assertIn("tools/silent-hub/remote-mcp/status_probe.py", spec["cmd"])
                self.assertEqual(spec["cmd"][-2:], ["--mode", action])
                self.assertEqual(spec["cwd"], "../../..")

    def test_group_counts_and_byte_size_reduction(self):
        all_names, default_bytes = self._tools_list("/mcp")
        self.assertEqual(len(all_names), 41)
        expected = {"muse": self.MUSE, "core": self.CORE, "chat": self.CHAT}
        counts = {"muse": 10, "core": 11, "chat": 16}
        for group, members in expected.items():
            with self.subTest(group=group):
                names, raw_len = self._tools_list(f"/mcp?group={group}")
                self.assertEqual(len(names), counts[group])
                self.assertEqual(set(names), members)
                self.assertLess(raw_len, default_bytes)
                self.assertTrue(set(names) <= set(all_names))
                # 다른 그룹의 전용 도구는 섞이지 않는다
                self.assertEqual(set(names) & self.UNGROUPED, set())
        # 세 그룹의 합집합과 겹침(3)으로 전체 41개가 정확히 분해된다
        union = self.MUSE | self.CORE | self.CHAT
        self.assertEqual(len(union), 34)
        self.assertEqual(len(self.MUSE & self.CORE), 3)
        self.assertEqual(union | self.UNGROUPED, set(all_names))
        self.assertFalse(union & self.UNGROUPED)

    def test_group_name_normalization_and_fallback_match_default(self):
        all_names, default_bytes = self._tools_list("/mcp")
        muse_names, muse_bytes = self._tools_list("/mcp?group=%20MUSE%20")
        self.assertEqual(set(muse_names), self.MUSE)
        self.assertEqual(muse_bytes, self._tools_list("/mcp?group=muse")[1])
        for path in ("/mcp?group=", "/mcp?group=%20", "/mcp?group=unknown",
                     "/mcp?group=musex", "/mcp?group=core2"):
            with self.subTest(path=path):
                names, raw_len = self._tools_list(path)
                self.assertEqual(names, all_names)
                self.assertEqual(raw_len, default_bytes)

    def test_group_and_compact_combine_without_changing_contract(self):
        muse_names, _ = self._tools_list("/mcp?group=muse&compact=1")
        self.assertEqual(set(muse_names), self.MUSE)
        chat_names, _ = self._tools_list("/mcp?compact=1&group=chat")
        self.assertEqual(set(chat_names), self.CHAT)
        # tools/list는 compact로 줄지 않는다(축약 대상은 tools/call 성공 응답)
        self.assertEqual(self._tools_list("/mcp?group=muse&compact=1")[1],
                         self._tools_list("/mcp?group=muse")[1])


class AgentChatGatingTest(_HttpHarness):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        echo = _write_script(self.dir, "echo.py", "print('ok')")
        self.base_actions = {"echo-ok": {"cmd": [sys.executable, echo]}}

    def _names_for(self, extra_config: dict) -> list[str]:
        self._start_server({"timeout_sec": 5, "actions": self.base_actions, **extra_config})
        names, _ = self._tools_list("/mcp")
        self._stop_server()
        return names

    def test_default_exposes_chat_hermes_and_agent_tools(self):
        names = self._names_for({})
        self.assertEqual(len(names), 13)
        for expected in ("pickle_chat_open", "agent_chat_open", "hermes_chat_open"):
            self.assertIn(expected, names)

    def test_agent_chat_enabled_false_hides_hermes_and_agent_tools(self):
        for value in (False, "false", 0, None):
            with self.subTest(value=value):
                names = self._names_for({"agent_chat_enabled": value})
                self.assertEqual(len(names), 5)
                self.assertIn("pickle_chat_open", names)
                for hidden in ("agent_chat_open", "hermes_chat_open"):
                    self.assertNotIn(hidden, names)
                # 그룹 필터도 숨긴 도구를 되살리지 못한다
                self._start_server({"timeout_sec": 5, "actions": self.base_actions,
                                    "agent_chat_enabled": value})
                chat_names, _ = self._tools_list("/mcp?group=chat")
                self._stop_server()
                self.assertEqual(sorted(chat_names), [
                    "pickle_chat_close", "pickle_chat_open",
                    "pickle_chat_read", "pickle_chat_send",
                ])

    def test_disabled_agent_tools_return_unknown_tool_error(self):
        self._start_server({"timeout_sec": 5, "actions": self.base_actions,
                            "agent_chat_enabled": False})
        for tool in ("agent_chat_open", "hermes_chat_send"):
            with self.subTest(tool=tool):
                status, data, _, _ = self._rpc(
                    "/mcp?compact=1", "tools/call", {"name": tool, "arguments": {}})
                self.assertEqual(status, 200)
                self.assertEqual(data["error"]["code"], -32602)
                self.assertEqual(data["error"]["message"], f"Unknown tool: {tool}")
                self.assertNotIn("result", data)

    def test_legacy_hermes_flag_and_precedence(self):
        names = self._names_for({"hermes_chat_enabled": False})
        self.assertEqual(len(names), 5)
        names = self._names_for({"hermes_chat_enabled": False, "agent_chat_enabled": True})
        self.assertEqual(len(names), 13)
        names = self._names_for({"hermes_chat_enabled": True, "agent_chat_enabled": False})
        self.assertEqual(len(names), 5)


class CompactHelpersEdgeTest(unittest.TestCase):
    """서버를 띄우지 않고 compact 헬퍼의 경계 분기를 고정한다."""

    def test_compact_action_payload_edge_shapes(self):
        self.assertIsNone(mod.compact_action_payload("a", None))
        self.assertIsNone(mod.compact_action_payload("a", {"ok": "true", "exit_code": 0}))
        self.assertIsNone(mod.compact_action_payload("a", {"ok": True, "exit_code": 1}))
        self.assertIsNone(mod.compact_action_payload(
            "a", {"ok": True, "exit_code": 0, "stdout": '{"ok": false, "error": "x"}'}))
        self.assertIsNone(mod.compact_action_payload(
            "a", {"ok": True, "exit_code": 0, "stdout": '{"ok": 0}'}))

        # stdout이 JSON 배열·스칼라이면 펼치지 않고 stdout 문자열 그대로 둔다
        parsed = mod.compact_action_payload(
            "a", {"ok": True, "exit_code": 0, "stdout": "[1, 2, 3]", "stderr": "", "elapsed_ms": 4})
        self.assertEqual(parsed, {"ok": True, "action": "a", "exit_code": 0, "stdout": "[1, 2, 3]"})
        parsed = mod.compact_action_payload(
            "a", {"ok": True, "exit_code": 0, "stdout": "", "stderr": " \n ", "elapsed_ms": 4})
        self.assertEqual(parsed, {"ok": True, "action": "a", "exit_code": 0})
        # JSON 객체가 아니면 stdout을 문자열로 보존하고, 공통 꼬리 상한(4000자)이 넘으면 최신 꼬리만 남긴다
        plain = mod.compact_action_payload("a", {"ok": True, "exit_code": 0})
        self.assertEqual(plain, {"ok": True, "action": "a", "exit_code": 0})
        long_text = "y" * 5000
        for action in ("other", "muse-read", "test-agent-bridge", "hub-status"):
            with self.subTest(action=action):
                trimmed = mod.compact_action_payload(
                    action, {"ok": True, "exit_code": 0, "stdout": long_text})
                self.assertTrue(trimmed["stdout"].startswith("[truncated 1000 chars from start]\n"))
                self.assertTrue(trimmed["stdout"].endswith("y" * 100))
        # 긴 stderr와 stdout JSON의 긴 문자열 필드도 같은 공통 상한으로 꼬리를 남긴다
        err_payload = mod.compact_action_payload(
            "test-anything",
            {"ok": True, "exit_code": 0, "stderr": "e" * 5000 + "ERR-END"})
        self.assertTrue(err_payload["stderr"].startswith("[truncated 1007 chars from start]\n"))
        self.assertTrue(err_payload["stderr"].endswith("ERR-END"))
        json_log = mod.compact_action_payload(
            "hub-status",
            {"ok": True, "exit_code": 0,
             "stdout": json.dumps({"ok": True, "running": True, "logs": "L" * 5000 + "LOG-END"})})
        self.assertTrue(json_log["logs"].startswith("[truncated 1007 chars from start]\n"))
        self.assertTrue(json_log["logs"].endswith("LOG-END"))
        self.assertEqual(json_log["running"], True)

    def test_compact_payload_never_lets_stdout_override_control_fields(self):
        parsed = mod.compact_action_payload(
            "muse-read",
            {"ok": True, "exit_code": 0,
             "stdout": json.dumps({"ok": True, "action": "spoofed", "exit_code": 9,
                                   "elapsed_ms": 1, "focus_before": "1", "room_state": "main"})},
        )
        self.assertEqual(parsed["action"], "muse-read")
        self.assertEqual(parsed["exit_code"], 0)
        self.assertNotIn("elapsed_ms", parsed)
        self.assertNotIn("focus_before", parsed)
        self.assertEqual(parsed["room_state"], "main")

    def test_compact_stderr_rules_on_success(self):
        benign = mod.compact_action_payload(
            "a", {"ok": True, "exit_code": 0, "stderr": WORKER_BENIGN_STDERR})
        self.assertNotIn("stderr", benign)
        mixed = mod.compact_action_payload(
            "a", {"ok": True, "exit_code": 0, "stderr": WORKER_BENIGN_STDERR + "warning: x\n"})
        self.assertEqual(mixed["stderr"], WORKER_BENIGN_STDERR + "warning: x\n")
        warn = mod.compact_action_payload(
            "a", {"ok": True, "exit_code": 0, "stderr": "warning: only\n"})
        self.assertEqual(warn["stderr"], "warning: only\n")

    def test_trim_newest_tail_drops_oldest_rows_and_items(self):
        for key in ("messages", "rows", "items"):
            with self.subTest(key=key):
                payload = {"ok": True, key: [{"text": "%03d " % i + "x" * 200} for i in range(20)]}
                trimmed = mod._trim_newest_tail(payload, 600)
                self.assertLessEqual(mod._compact_json_size(trimmed), 600)
                self.assertGreaterEqual(len(trimmed[key]), 1)
                self.assertIn("truncated", trimmed)
                self.assertTrue(trimmed["truncated"].startswith(f"[truncated "))
                self.assertIn(f"earlier {key} from start]", trimmed["truncated"])
                self.assertIn("019", json.dumps(trimmed[key][-1]))

    def test_trim_newest_tail_single_row_and_long_string_field(self):
        # 행이 1개뿐이면 행은 버리지 않고, 긴 최상위 문자열 필드만 꼬리로 자른다
        payload = {"ok": True, "messages": ["0" + "x" * 100], "note": "n" * 500}
        trimmed = mod._trim_newest_tail(payload, 500)
        self.assertEqual(len(trimmed["messages"]), 1)
        self.assertEqual(trimmed["messages"][0], "0" + "x" * 100)
        self.assertTrue(trimmed["note"].startswith("[truncated 250 chars from start]\n"))
        self.assertTrue(trimmed["note"].endswith("n" * 250))
        self.assertLessEqual(mod._compact_json_size(trimmed), 500)

        empty_rows = {"ok": True, "rows": []}
        self.assertIs(mod._trim_newest_tail(empty_rows, 10), empty_rows)
        self.assertEqual(empty_rows["rows"], [])

    def test_compact_tool_payload_edge_shapes(self):
        self.assertIsNone(mod.compact_tool_payload(None))
        self.assertIsNone(mod.compact_tool_payload({"error": "no ok"}))
        self.assertIsNone(mod.compact_tool_payload({"ok": False, "session_id": "s"}))
        payload = {"ok": True, "session_id": "s", "reply": "hi", "elapsed_ms": 7,
                   "stderr": WORKER_BENIGN_STDERR, "focus_before": "1"}
        self.assertEqual(mod.compact_tool_payload(payload),
                         {"ok": True, "session_id": "s", "reply": "hi"})
        warned = dict(payload, stderr="warning: careful\n")
        self.assertEqual(mod.compact_tool_payload(warned)["stderr"], "warning: careful\n")

    def test_build_compact_rpc_result_shape(self):
        result = mod.build_compact_rpc_result({"ok": True, "action": "a", "exit_code": 0})
        self.assertEqual(result, {
            "content": [{"type": "text",
                         "text": '{"ok":true,"action":"a","exit_code":0}'}],
            "isError": False,
        })

    def test_compact_json_size_has_no_whitespace_overhead(self):
        value = {"a": 1, "b": ["x", "y"]}
        self.assertEqual(mod._compact_json_size(value),
                         len('{"a":1,"b":["x","y"]}'))
        self.assertLess(mod._compact_json_size(value), len(json.dumps(value)))

    def test_filter_tools_by_group_identity_and_normalization(self):
        tools = [
            {"name": "muse_status"}, {"name": "status"}, {"name": "git_pull"},
            {"name": "relay_health"}, {"name": "bridge_restart"},
            {"name": "batch_status"}, {"name": "ports_check"},
            {"name": "kakao_send"}, {"name": "pickle_chat_read"}, {"name": "agent_chat_open"},
            {"name": "hermes_chat_close"}, {"name": "discord_status"},
            {"name": "peerchat_status"}, {"name": "open_widget"}, {"name": "muse_extra"},
        ]
        # 모르는 그룹·빈 값은 같은 리스트 객체를 그대로 돌려준다
        self.assertIs(mod.filter_tools_by_group(tools, None), tools)
        self.assertIs(mod.filter_tools_by_group(tools, ""), tools)
        self.assertIs(mod.filter_tools_by_group(tools, "nope"), tools)
        self.assertEqual([t["name"] for t in mod.filter_tools_by_group(tools, " MUSE ")],
                         ["muse_status", "status", "git_pull", "muse_extra"])
        self.assertEqual([t["name"] for t in mod.filter_tools_by_group(tools, "Core")],
                         ["status", "git_pull", "relay_health", "bridge_restart",
                          "batch_status", "ports_check"])
        self.assertEqual([t["name"] for t in mod.filter_tools_by_group(tools, "chat")],
                         ["kakao_send", "pickle_chat_read", "agent_chat_open",
                          "hermes_chat_close", "discord_status", "peerchat_status"])

    def test_tool_matches_group_matrix(self):
        for name, group, expected in (
            ("muse_status", "muse", True), ("muse_status", "core", False),
            ("status", "muse", True), ("status", "core", True), ("status", "chat", False),
            ("git_status", "muse", True), ("git_pull", "core", True),
            ("relay_health", "muse", False), ("relay_health", "core", True),
            ("bridge_restart", "core", True),
            ("batch_status", "core", True), ("batch_status", "muse", False),
            ("hub_status", "core", True), ("webhook_status", "core", True),
            ("git_log_short", "core", True), ("tailscale_status", "core", True),
            ("ports_check", "core", True), ("ports_check", "chat", False),
            ("kakao_send", "chat", True), ("pickle_chat_read", "chat", True),
            ("agent_chat_open", "chat", True), ("hermes_chat_open", "chat", True),
            ("discord_status", "chat", True), ("peerchat_status", "chat", True),
            ("discord_restart", "chat", False), ("open_widget", "muse", False),
            ("anything", "unknown-group", True),
        ):
            with self.subTest(name=name, group=group):
                self.assertIs(mod._tool_matches_group(name, group), expected)

    def test_benign_worker_stderr_rejects_non_string_input(self):
        for value in (None, b"worker", 5, ["line"]):
            self.assertFalse(mod.is_benign_worker_stderr(value), value)
        # 줄 끝 공백이나 형식 밖 토큰이 붙으면 거부한다
        self.assertFalse(mod.is_benign_worker_stderr(
            "2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker start profile=muse action=status \r\n"))
        self.assertFalse(mod.is_benign_worker_stderr(
            "2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker done profile=muse action=status ok=True extra\n"))
        # 타임스탬프가 있는 단일 start 줄과 ok=True done 줄은 정보 로그로 본다
        self.assertTrue(mod.is_benign_worker_stderr(
            "2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker start profile=muse action=status\n"))
        self.assertTrue(mod.is_benign_worker_stderr(
            "2027-01-02 00:08:03.959 [silent_sdk][control-chat-ui] worker done profile=muse action=status ok=True\n"))

    def test_truncate_boundary_keeps_valid_utf8_and_marker(self):
        self.assertEqual(mod._truncate("hello", 5), "hello")
        text = "가" * 10  # UTF-8 30바이트
        truncated = mod._truncate(text, 7)  # 경계가 3바이트 문자 중간을 자른다
        self.assertTrue(truncated.endswith("\n...[truncated]"))
        body = truncated[: -len("\n...[truncated]")]
        self.assertEqual(body, "가가")
        self.assertNotIn("\ufffd", truncated)
        self.assertLessEqual(len(body.encode("utf-8")), 7)


class McpProtocolContractTest(_HttpHarness):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        echo = _write_script(self.dir, "echo.py", "print('ok')")
        need = _write_script(
            self.dir, "need.py",
            "import json, sys; print(json.dumps({'ok': True, 'argv': sys.argv[1:]}))")
        self._start_server({
            "timeout_sec": 5,
            "max_output_bytes": 1024,
            "actions": {
                "echo-ok": {"cmd": [sys.executable, echo]},
                "need-arg": {"cmd": [sys.executable, need],
                             "args": {"name": {"type": "string", "flag": "--name",
                                               "required": True}}},
            },
        })

    def test_initialize_contract_and_session_id_echo(self):
        status, data, _, headers = self._rpc(
            "/mcp", "initialize",
            {"protocolVersion": "2025-03-26",
             "clientInfo": {"name": "contract-client", "version": "1.0"}},
            headers={"Mcp-Session-Id": "session-abc"})
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("mcp-session-id"), "session-abc")
        self.assertEqual(data["jsonrpc"], "2.0")
        self.assertEqual(data["id"], 7)
        result = data["result"]
        self.assertEqual(result["protocolVersion"], "2025-03-26")
        self.assertEqual(result["capabilities"], {"tools": {}})
        self.assertEqual(result["serverInfo"], {"name": "remote-mcp", "version": "1.0.0"})
        self.assertTrue(result["instructions"])
        # 세션 헤더가 없으면 새 UUID를 발급한다
        status2, _, _, headers2 = self._rpc("/mcp", "initialize", {})
        self.assertEqual(status2, 200)
        session = headers2.get("mcp-session-id")
        self.assertRegex(session, r"^[0-9a-f-]{36}$")

    def test_notifications_initialized_returns_202_with_empty_body(self):
        status, raw, headers = self._request(
            "POST", "/mcp",
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            headers={"Mcp-Session-Id": "session-xyz"})
        self.assertEqual(status, 202)
        self.assertEqual(raw, b"")
        self.assertEqual(headers.get("mcp-session-id"), "session-xyz")
        self.assertEqual(headers.get("content-length"), "0")

    def test_unknown_method_and_unknown_tool_error_codes(self):
        status, data, _, _ = self._rpc("/mcp", "resources/list", {})
        self.assertEqual(status, 200)
        self.assertEqual(data["error"]["code"], -32601)
        self.assertEqual(data["error"]["message"], "Method not found: resources/list")
        for tool in ("nope", "muse-status", ""):
            with self.subTest(tool=tool):
                status, data, _, _ = self._rpc(
                    "/mcp", "tools/call", {"name": tool, "arguments": {}})
                self.assertEqual(status, 200)
                self.assertEqual(data["error"]["code"], -32602)
                self.assertEqual(data["error"]["message"], f"Unknown tool: {tool}")

    def test_delete_and_unknown_routes(self):
        status, raw, _ = self._request("DELETE", "/mcp", token=TOKEN,
                                       headers={"Mcp-Session-Id": "s"})
        self.assertEqual(status, 204)
        self.assertEqual(raw, b"")
        status, raw, _ = self._request("DELETE", "/run", token=TOKEN)
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(raw)["error"], "not_found")
        for method, path in (("GET", "/"), ("GET", "/mcp"), ("POST", "/other")):
            with self.subTest(method=method, path=path):
                status, raw, _ = self._request(method, path, token=TOKEN)
                self.assertEqual(status, 404)
                self.assertEqual(json.loads(raw), {"ok": False, "error": "not_found"})

    def test_auth_failures_are_401_and_audited(self):
        for token in (None, "", "wrong-token"):
            with self.subTest(token=token):
                status, raw, _ = self._request(
                    "POST", "/mcp?compact=1",
                    {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                    token=token, headers={"X-Forwarded-For": "203.0.113.9, 10.0.0.1"})
                self.assertEqual(status, 401)
                self.assertEqual(json.loads(raw), {"ok": False, "error": "unauthorized"})
        entries = [json.loads(line) for line in
                   self.audit_path.read_text(encoding="utf-8").splitlines()]
        denied = [e for e in entries if e.get("event") == "auth_denied"]
        self.assertEqual(len(denied), 3)
        self.assertEqual(denied[0]["path"], "/mcp")
        self.assertEqual(denied[0]["client_ip"], "203.0.113.9")
        self.assertIsInstance(denied[0]["ts"], float)

    def test_invalid_content_length_and_json_errors(self):
        status, raw, _ = self._request("POST", "/mcp", b"")
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(raw), {"ok": False, "error": "invalid_content_length"})
        status, raw, _ = self._request("POST", "/mcp", b"{not json")
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(raw), {"ok": False, "error": "invalid_json"})
        status, raw, _ = self._request("POST", "/mcp", [1, 2, 3])
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(raw), {"ok": False, "error": "invalid_json"})
        status, raw, _ = self._request(
            "POST", "/mcp", b"{}", headers={"Content-Length": "300000"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(raw), {"ok": False, "error": "invalid_content_length"})

    def test_run_endpoint_contract_and_audit(self):
        status, raw, headers = self._request(
            "POST", "/run?compact=1", {"action": "echo-ok"},
            headers={"X-Forwarded-For": "198.51.100.7, 10.0.0.2"})
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers.get("content-type", ""))
        data = json.loads(raw)
        self.assertEqual(set(data), {"ok", "action", "exit_code", "elapsed_ms", "stdout", "stderr"})
        self.assertEqual(data["ok"], True)
        self.assertEqual(data["action"], "echo-ok")
        self.assertEqual(data["stdout"], "ok\n")
        self.assertIsInstance(data["elapsed_ms"], int)

        status, raw, _ = self._request("POST", "/run", {"action": "rm -rf /"})
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(raw)["error"], "action_not_allowed")
        status, raw, _ = self._request("POST", "/run", {})
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(raw)["error"], "action_not_allowed")
        # /run은 인자를 받지 않으므로 필수 인자 action은 400으로 거절된다
        status, raw, _ = self._request("POST", "/run", {"action": "need-arg"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(raw)["error"], "missing_required_argument: name")

        entries = [json.loads(line) for line in
                   self.audit_path.read_text(encoding="utf-8").splitlines()]
        run_events = [e for e in entries if e.get("event") == "run"]
        self.assertEqual(run_events[0]["action"], "echo-ok")
        self.assertEqual(run_events[0]["exit_code"], 0)
        self.assertEqual(run_events[0]["client_ip"], "198.51.100.7")
        self.assertEqual([e["event"] for e in entries if e.get("event") == "action_denied"],
                         ["action_denied", "action_denied"])
        self.assertNotIn(TOKEN, self.audit_path.read_text(encoding="utf-8"))

    def test_tools_list_action_schema_contract(self):
        status, data, _, _ = self._rpc("/mcp", "tools/list", {})
        self.assertEqual(status, 200)
        by_name = {tool["name"]: tool for tool in data["result"]["tools"]}
        need = by_name["need_arg"]
        self.assertEqual(need["inputSchema"], {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "additionalProperties": False,
            "required": ["name"],
        })
        echo = by_name["echo_ok"]
        self.assertEqual(echo["inputSchema"], {
            "type": "object", "properties": {}, "additionalProperties": False,
        })
        self.assertEqual(echo["description"], "Run allowlisted action 'echo-ok'")
        # 기본 도구 순서는 action 이름 정렬 + 세션 도구
        names = [tool["name"] for tool in data["result"]["tools"]]
        self.assertEqual(names[:2], ["echo_ok", "need_arg"])
        self.assertIn("pickle_chat_open", names)

    def test_tools_call_without_arguments_uses_empty_dict(self):
        result, _, req_id = self._call("/mcp?verbose=1", "echo_ok", None, req_id=99)
        self.assertEqual(req_id, 99)
        self.assertIs(result["isError"], False)
        self.assertEqual(result["structuredContent"]["stdout"], "ok\n")
        # 기본(compact)에서는 같은 호출이 한 줄 JSON으로 돌아온다
        compact, _, req_id = self._call("/mcp", "echo_ok", None, req_id=100)
        self.assertEqual(req_id, 100)
        parsed = json.loads(compact["content"][0]["text"])
        self.assertEqual(parsed["stdout"], "ok\n")
        self.assertEqual(parsed["action"], "echo-ok")


if __name__ == "__main__":
    unittest.main()
