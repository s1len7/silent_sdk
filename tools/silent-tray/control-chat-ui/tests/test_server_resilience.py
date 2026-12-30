"""Unit tests for server.py error codes, transient retry, and quiet completion wait."""

import itertools
import sys
import time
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

    def test_ask_and_wait_takes_signal_baseline_before_send_and_accepts_on_signal(self):
        state = {"sig": ("before-send",)}
        waits = []

        def fake_call_tool(name, arguments):
            if name == "chat_send":
                # 전송 확인(chat_send) 중에 신호 파일이 갱신되는 빠른 답변 상황
                state["sig"] = ("after-send",)
            return {"ok": True}

        reads = [
            {"ok": True, "messages": ["old"]},
            {"ok": True, "messages": ["old", "hi", "the reply"]},
        ]

        def fake_worker(*args, **kwargs):
            return reads.pop(0)

        def fake_wait(profile, baseline, deadline, fallback_seconds=2.0, **kwargs):
            waits.append((baseline, fallback_seconds))
            return True

        with (
            mock.patch.object(server, "run_worker", side_effect=fake_worker),
            mock.patch.object(server, "call_tool", side_effect=fake_call_tool),
            mock.patch.object(server, "_reply_signal", side_effect=lambda p: state["sig"]),
            mock.patch.object(server, "_wait_reply_signal", side_effect=fake_wait),
        ):
            res = server.ask_and_wait("muse", "hi", timeout=10.0)
        self.assertTrue(res["ok"])
        self.assertTrue(res["reply_done"])
        self.assertEqual(res["reply"], "the reply")
        self.assertTrue(res["signal_used"])
        # 전송 전에 찍은 서명을 기준선으로 넘겨야 전송 확인 중 갱신을 놓치지 않는다.
        self.assertEqual(waits[0][0], ("before-send",))
        # 신호가 안정화된 뒤의 첫 읽기에서 바로 반환해야 한다 (추가 읽기 없음).
        self.assertEqual(reads, [])

    def test_ask_and_wait_without_signal_needs_two_identical_reads(self):
        reads = [
            {"ok": True, "messages": ["old"]},
            {"ok": True, "messages": ["old", "hi", "partial"]},
            {"ok": True, "messages": ["old", "hi", "partial answer"]},
            {"ok": True, "messages": ["old", "hi", "partial answer"]},
        ]

        def fake_worker(*args, **kwargs):
            return reads.pop(0)

        with (
            mock.patch.object(server, "run_worker", side_effect=fake_worker),
            mock.patch.object(server, "call_tool", return_value={"ok": True}),
            mock.patch.object(server, "_reply_signal", return_value=None),
            mock.patch.object(server, "_wait_reply_signal", return_value=False),
        ):
            res = server.ask_and_wait("muse", "hi", timeout=10.0)
        self.assertTrue(res["ok"])
        self.assertTrue(res["reply_done"])
        self.assertEqual(res["reply"], "partial answer")
        self.assertFalse(res["signal_used"])
        self.assertEqual(reads, [])

    def test_ask_and_wait_short_fallback_after_signal_without_reply(self):
        reads = [
            {"ok": True, "messages": ["old"]},
            {"ok": True, "messages": ["old", "hi"]},
            {"ok": True, "messages": ["old", "hi", "reply"]},
            {"ok": True, "messages": ["old", "hi", "reply"]},
        ]
        wait_results = iter([True, False, False])
        fallbacks = []

        def fake_worker(*args, **kwargs):
            return reads.pop(0)

        def fake_wait(profile, baseline, deadline, fallback_seconds=2.0, **kwargs):
            fallbacks.append(fallback_seconds)
            return next(wait_results, False)

        with (
            mock.patch.object(server, "run_worker", side_effect=fake_worker),
            mock.patch.object(server, "call_tool", return_value={"ok": True}),
            mock.patch.object(server, "_reply_signal", return_value=("sig",)),
            mock.patch.object(server, "_wait_reply_signal", side_effect=fake_wait),
        ):
            res = server.ask_and_wait("muse", "hi", timeout=10.0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["reply"], "reply")
        self.assertEqual(fallbacks[:2], [2.0, 0.5])
        self.assertEqual(reads, [])

    def test_wait_reply_signal_returns_after_signature_settles(self):
        seq = iter([("sig", 1), ("sig", 2), ("sig", 2)])
        with mock.patch.object(server, "_reply_signal", side_effect=lambda p: next(seq)):
            got = server._wait_reply_signal(
                "muse", ("sig", 0), time.time() + 5.0,
                fallback_seconds=1.0, settle_seconds=0.01, settle_max_seconds=1.0,
            )
        self.assertTrue(got)

    def test_wait_reply_signal_debounce_is_bounded_when_file_keeps_changing(self):
        counter = itertools.count()
        with mock.patch.object(server, "_reply_signal", side_effect=lambda p: ("sig", next(counter))):
            start = time.time()
            got = server._wait_reply_signal(
                "muse", ("sig", -1), start + 30.0,
                fallback_seconds=2.0, settle_seconds=0.05, settle_max_seconds=0.2,
            )
            elapsed = time.time() - start
        self.assertTrue(got)
        self.assertLess(elapsed, 2.0)


if __name__ == "__main__":
    unittest.main()
