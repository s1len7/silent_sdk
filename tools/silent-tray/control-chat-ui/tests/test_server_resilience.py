"""Unit tests for server.py error codes, transient retry, and quiet completion wait."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402


class TestServerResilience(unittest.TestCase):
    def test_classify_error_code(self):
        self.assertEqual(server.classify_error_code("send button missing"), "send_button_missing")
        self.assertEqual(server.classify_error_code("input value mismatch"), "input_mismatch")
        self.assertEqual(server.classify_error_code("reply timeout"), "reply_timeout")
        self.assertEqual(server.classify_error_code("UIA timeout waiting"), "transient_timeout")
        self.assertEqual(server.classify_error_code("profile is required"), "profile_missing")

    def test_retry_only_on_read_safe_transient_error(self):
        calls = []

        def fake_worker(action, profile, **kwargs):
            calls.append(action)
            if len(calls) == 1:
                return {"ok": False, "error": "UIA timeout"}
            return {"ok": True, "messages": ["hi"]}

        with mock.patch.object(server, "run_worker", side_effect=fake_worker):
            res = server.run_worker_with_retry("read", "muse", retries=1, retry_delay=0.0)
        self.assertTrue(res["ok"])
        self.assertEqual(calls, ["read", "read"])

        calls.clear()
        with mock.patch.object(server, "run_worker", side_effect=fake_worker):
            res = server.run_worker_with_retry("send", "muse", retries=2, retry_delay=0.0, text="x")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "transient_timeout")
        self.assertEqual(calls, ["send"])

    def test_ask_and_wait_respects_quiet_seconds(self):
        reads = [
            {"ok": True, "messages": []},
            {"ok": True, "messages": ["hi", "final reply"]},
            {"ok": True, "messages": ["hi", "final reply"]},
            {"ok": True, "messages": ["hi", "final reply"]},
        ]
        clock = iter([100.0, 100.1, 100.2, 100.3, 101.5, 102.0])
        with (
            mock.patch.object(server, "run_worker", side_effect=reads),
            mock.patch.object(server, "call_tool", return_value={"ok": True}),
            mock.patch.object(server, "_wait_reply_signal", return_value=False),
            mock.patch.object(server, "_reply_signal", return_value=0),
            mock.patch.object(server.time, "time", side_effect=lambda: next(clock, 105.0)),
        ):
            res = server.ask_and_wait("muse", "hi", timeout=10.0, quiet_seconds=1.0)
        self.assertTrue(res["ok"])
        self.assertTrue(res["reply_done"])
        self.assertEqual(res["reply"], "final reply")


if __name__ == "__main__":
    unittest.main()
