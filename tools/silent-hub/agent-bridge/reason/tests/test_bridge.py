import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bridge  # noqa: E402
from bridge import clean_body, parse_messages  # noqa: E402


FAKE_MCP_TEMPLATE = '''import json, sys, time
mode = {mode!r}
{extra}
if mode == "stderr_flood":
    for i in range(4000):
        sys.stderr.write("noise line %d %s\\n" % (i, "x" * 80))
    sys.stderr.flush()
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    if "id" not in msg:
        continue
    method = msg.get("method")
    if method == "tools/call" and mode in ("silent", "stubborn"):
        time.sleep(60)
        continue
    if method == "tools/call":
        result = {{"content": [{{"type": "text", "text": "No messages."}}]}}
    else:
        result = {{}}
    sys.stdout.write(json.dumps({{"jsonrpc": "2.0", "id": msg["id"], "result": result}}) + "\\n")
    sys.stdout.flush()
'''


def _make_mcp_exe(tmpdir: str, mode: str) -> str:
    script = Path(tmpdir) / "fake_mcp.py"
    extra = ""
    if mode == "stubborn":
        extra = "import signal\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    script.write_text(
        FAKE_MCP_TEMPLATE.format(mode=mode, extra=extra), encoding="utf-8"
    )
    if os.name == "nt":
        launcher = Path(tmpdir) / "fake_mcp.cmd"
        launcher.write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
        return str(launcher)
    launcher = Path(tmpdir) / "fake_mcp"
    launcher.write_text(f"#!{sys.executable}\n" + script.read_text(encoding="utf-8"), encoding="utf-8")
    launcher.chmod(0o755)
    return str(launcher)


def _cfg(tmpdir: str, exe: str, **overrides) -> dict:
    cfg = dict(bridge.DEFAULTS)
    cfg.update(
        {
            "mcp_exe": exe,
            "working_directory": str(tmpdir),
            "agent_name": "test-agent",
            "wait_secs": 1,
            "mcp_call_timeout_seconds": 0.5,
        }
    )
    cfg.update(overrides)
    return cfg


class ParseMessagesTests(unittest.TestCase):
    def test_parse_empty(self):
        self.assertEqual(parse_messages("No messages."), [])
        self.assertEqual(parse_messages(""), [])

    def test_parse_json(self):
        text = '{"unread":1,"messages":[{"id":"1","from":"a/b","body":"hi"}]}'
        self.assertEqual(
            parse_messages(text),
            [{"id": "1", "from": "a/b", "body": "hi"}],
        )

    def test_parse_reason_message_tag(self):
        text = (
            '<reason-message from="hyeong-il/muse" agent="cli" id="ABC">\n'
            "hello\n</reason-message>"
        )
        self.assertEqual(
            parse_messages(text),
            [{"id": "ABC", "from": "hyeong-il/muse", "body": "hello"}],
        )

    def test_clean_body(self):
        self.assertEqual(
            clean_body('<reason-message from="x" id="1">hi</reason-message>'),
            "hi",
        )


class ReasonMcpDurabilityTests(unittest.TestCase):
    def test_stderr_flood_is_drained_without_deadlock(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = _make_mcp_exe(tmp, "stderr_flood")
            mcp = bridge.ReasonMcp(_cfg(tmp, exe), call_timeout=10)
            try:
                text = mcp.tool("check_inbox", {"wait_secs": 1}, timeout_secs=10)
                self.assertEqual(text, "No messages.")
                self.assertIn("noise line 3999", mcp.stderr_tail())
                self.assertLessEqual(len(mcp._stderr_tail), bridge.STDERR_TAIL_LINES)
            finally:
                mcp.close()

    def test_silent_mcp_times_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = _make_mcp_exe(tmp, "silent")
            mcp = bridge.ReasonMcp(_cfg(tmp, exe), call_timeout=10)
            try:
                started = time.monotonic()
                with self.assertRaises(TimeoutError) as ctx:
                    mcp.tool("check_inbox", {"wait_secs": 1}, timeout_secs=0.4)
                elapsed = time.monotonic() - started
                self.assertLess(elapsed, 3.0)
                self.assertIn("timed out after 0.4s", str(ctx.exception))
            finally:
                mcp.close()
            self.assertIsNotNone(mcp.proc.poll())

    @unittest.skipIf(os.name == "nt", "SIGTERM ignore is POSIX-specific")
    def test_close_kills_process_that_ignores_terminate(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = _make_mcp_exe(tmp, "stubborn")
            mcp = bridge.ReasonMcp(_cfg(tmp, exe), call_timeout=10)
            with mock.patch.object(bridge, "TERMINATE_GRACE_SECONDS", 0.2):
                started = time.monotonic()
                mcp.close()
                elapsed = time.monotonic() - started
            self.assertIsNotNone(mcp.proc.poll())
            self.assertGreaterEqual(elapsed, 0.2)
            self.assertLess(elapsed, 5.0)


class _FakeMcp:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.closed = 0

    def tool(self, name, arguments, *, timeout_secs=None):
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def close(self):
        self.closed += 1


class RunBridgeTests(unittest.TestCase):
    def test_backoff_then_gives_up_after_three_restarts(self):
        attempts = []

        def factory(cfg):
            attempts.append(1)
            raise RuntimeError("mcp died")

        sleeps = []
        with mock.patch.object(bridge, "log_line") as log_mock:
            code = bridge.run_bridge(
                _cfg(".", "unused"), relay=None, mcp_factory=factory, sleep=sleeps.append
            )
        self.assertEqual(code, 1)
        self.assertEqual(sleeps, [1.0, 5.0, 30.0])
        self.assertEqual(len(attempts), 4)
        messages = [call.args[1] for call in log_mock.call_args_list]
        self.assertTrue(any("restart 1/3 in 1s" in m for m in messages))
        self.assertTrue(any("restart 3/3 in 30s" in m for m in messages))
        giving_up = [m for m in messages if "giving up after 3 restarts" in m]
        self.assertEqual(len(giving_up), 1)

    def test_successful_poll_resets_failure_count(self):
        fakes = []

        def factory(cfg):
            if not fakes:
                fake = _FakeMcp(["No messages.", RuntimeError("dropped")])
                fakes.append(fake)
                return fake
            raise SystemExit(0)

        sleeps = []
        with mock.patch.object(bridge, "log_line"):
            with self.assertRaises(SystemExit):
                bridge.run_bridge(
                    _cfg(".", "unused"), relay=None, mcp_factory=factory, sleep=sleeps.append
                )
        # 정상 응답 뒤 실패는 첫 번째 실패이므로 5초가 아니라 1초 백오프를 쓴다.
        self.assertEqual(sleeps, [1.0])
        self.assertEqual(fakes[0].closed, 1)


if __name__ == "__main__":
    unittest.main()
