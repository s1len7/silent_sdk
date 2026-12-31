"""chat_session 단위 테스트. 워커는 가짜 채팅 목록으로 대체한다."""

import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock
from pathlib import Path

import chat_session
from chat_session import ChatSessionManager, new_messages


class FakeWorker:
    """보내면 내 행이 붙고, 다음 읽기부터 답 행이 붙는 가짜 워커."""

    def __init__(self, quota_limited=False):
        self.messages = ["이전 대화 1", "이전 답 1"]
        self.quota_limited = quota_limited
        self.pending_reply = None
        self.sent_texts = []

    def __call__(self, action, text=None, count=None, timeout_seconds=None):
        if action == "status":
            return {
                "ok": True,
                "running": True,
                "quota_limited": self.quota_limited,
                "can_send": not self.quota_limited,
            }
        if action == "read":
            if self.pending_reply is not None:
                self.messages.append(self.pending_reply)
                self.pending_reply = None
            return {"ok": True, "messages": list(self.messages[-(count or 10):])}
        if action == "send":
            if self.quota_limited:
                return {"ok": False, "error": "quota_limited"}
            self.sent_texts.append(text)
            self.messages.append(text)
            self.pending_reply = f"피클, 답: {text[:20]}"
            return {"ok": True, "sent": True}
        return {"ok": False, "error": "unknown action"}


class SilentWorker(FakeWorker):
    """답이 오지 않는 워커."""

    def __call__(self, action, text=None, count=None, timeout_seconds=None):
        result = super().__call__(action, text=text, count=count, timeout_seconds=timeout_seconds)
        self.pending_reply = None
        return result


class TestNewMessages(unittest.TestCase):
    def test_appended(self):
        self.assertEqual(new_messages(["a", "b"], ["a", "b", "c"]), ["c"])

    def test_window_shifted(self):
        self.assertEqual(new_messages(["a", "b", "c"], ["b", "c", "d"]), ["d"])

    def test_last_row_grew(self):
        self.assertEqual(new_messages(["a", "답"], ["a", "답변 완성"]), ["답변 완성"])

    def test_no_change(self):
        self.assertEqual(new_messages(["a"], ["a"]), [])


class TestChatSession(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.state_path = Path(self.tmpdir.name) / "chat_session.json"
        self.worker = FakeWorker()
        self.clock = [0.0]

        def fake_sleep(seconds):
            self.clock[0] += seconds

        self.manager = ChatSessionManager(
            state_path=self.state_path,
            worker=self.worker,
            sleep=fake_sleep,
            monotonic=lambda: self.clock[0],
        )

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_open_send_read_close_round_trip(self):
        opened = self.manager.call_tool(
            "pickle_chat_open", {"topic": "인사 테스트", "timeout_seconds": 30, "poll_seconds": 1}
        )
        self.assertTrue(opened["ok"], opened)
        self.assertEqual(len(opened["reply"]), 1)
        session_id = opened["session_id"]

        sent = self.manager.call_tool(
            "pickle_chat_send",
            {"session_id": session_id, "message": "안녕", "timeout_seconds": 30, "poll_seconds": 1},
        )
        self.assertTrue(sent["ok"], sent)
        self.assertEqual(sent["reply"], ["피클, 답: 안녕"])
        self.assertEqual(sent["sent_count"], 2)

        read = self.manager.call_tool("pickle_chat_read", {"session_id": session_id})
        self.assertTrue(read["ok"], read)
        self.assertEqual(read["messages"], [])

        closed = self.manager.call_tool("pickle_chat_close", {"session_id": session_id})
        self.assertTrue(closed["ok"], closed)
        self.assertTrue(closed["closing_sent"])

        reused = self.manager.call_tool(
            "pickle_chat_send", {"session_id": session_id, "message": "또"}
        )
        self.assertFalse(reused["ok"])
        self.assertEqual(reused["error"], "session_closed")

    def test_sender_prefix_from_config(self):
        manager = ChatSessionManager(
            state_path=self.state_path,
            worker=self.worker,
            sleep=lambda s: self.clock.__setitem__(0, self.clock[0] + s),
            monotonic=lambda: self.clock[0],
            sender_prefix="[테스트] ",
        )
        opened = manager.call_tool(
            "pickle_chat_open", {"topic": "접두사", "timeout_seconds": 30, "poll_seconds": 1}
        )
        self.assertTrue(opened["ok"], opened)
        self.assertTrue(self.worker.sent_texts[0].startswith("[테스트] [Pickle 세션 시작"))
        closed = manager.call_tool(
            "pickle_chat_close", {"session_id": opened["session_id"]}
        )
        self.assertTrue(closed["ok"], closed)
        self.assertTrue(self.worker.sent_texts[-1].startswith("[테스트] [Pickle 세션 종료"))

    def test_second_open_rejected(self):
        opened = self.manager.call_tool("pickle_chat_open", {"topic": "첫째", "timeout_seconds": 30})
        self.assertTrue(opened["ok"], opened)
        again = self.manager.call_tool("pickle_chat_open", {"topic": "둘째"})
        self.assertFalse(again["ok"])
        self.assertEqual(again["error"], "session_already_open")
        self.assertEqual(again["session_id"], opened["session_id"])

    def test_quota_limited_open_rejected(self):
        self.worker.quota_limited = True
        opened = self.manager.call_tool("pickle_chat_open", {"topic": "한도"})
        self.assertFalse(opened["ok"])
        self.assertEqual(opened["error"], "quota_limited")
        self.assertEqual(self.worker.sent_texts, [])

    def test_timeout_keeps_session_and_read_picks_up_late_reply(self):
        silent = SilentWorker()
        manager = ChatSessionManager(
            state_path=self.state_path,
            worker=silent,
            sleep=lambda s: self.clock.__setitem__(0, self.clock[0] + s),
            monotonic=lambda: self.clock[0],
        )
        opened = manager.call_tool(
            "pickle_chat_open", {"topic": "무응답", "timeout_seconds": 2, "poll_seconds": 1}
        )
        self.assertTrue(opened["ok"], opened)
        self.assertTrue(opened["timed_out"])
        self.assertEqual(opened["reply"], [])

        silent.messages.append("피클, 늦은 답")
        read = manager.call_tool("pickle_chat_read", {"session_id": opened["session_id"]})
        self.assertEqual(read["messages"], ["피클, 늦은 답"])

    def test_unknown_session_rejected(self):
        result = self.manager.call_tool("pickle_chat_read", {"session_id": "nope"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "session_not_found")


class SlowWorker(FakeWorker):
    """각 동작이 오래 걸리는 워커. 실제 워커처럼 동작별 상한을 지킨다."""

    CAPS = {"status": 20, "read": 20, "send": 45}

    def __init__(self, clock, duration=15):
        super().__init__()
        self.clock = clock
        self.duration = duration

    def __call__(self, action, text=None, count=None, timeout_seconds=None):
        budget = self.CAPS[action]
        if timeout_seconds is not None:
            budget = min(budget, timeout_seconds)
        self.clock[0] += min(self.duration, budget)
        if self.duration > budget:
            return {"ok": False, "error": "worker timeout", "unknown": True}
        return super().__call__(action, text=text, count=count)


class TestBudgetAndSaveOrder(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.state_path = Path(self.tmpdir.name) / "chat_session.json"
        self.clock = [0.0]

    def tearDown(self):
        self.tmpdir.cleanup()

    def make_manager(self, worker):
        return ChatSessionManager(
            state_path=self.state_path,
            worker=worker,
            sleep=lambda sec: self.clock.__setitem__(0, self.clock[0] + sec),
            monotonic=lambda: self.clock[0],
        )

    def test_open_total_time_within_budget(self):
        manager = self.make_manager(SlowWorker(self.clock, duration=15))
        opened = manager.call_tool(
            "pickle_chat_open",
            {"topic": "느린 워커", "timeout_seconds": 45, "poll_seconds": 3},
        )
        self.assertLessEqual(self.clock[0], chat_session.TOTAL_BUDGET_SECONDS)
        self.assertTrue(opened["ok"], opened)

    def test_session_saved_before_reply_wait(self):
        seen = []
        state_path = self.state_path

        class CheckingWorker(FakeWorker):
            def __call__(self, action, text=None, count=None, timeout_seconds=None):
                if action == "read" and self.sent_texts:
                    state = json.loads(state_path.read_text(encoding="utf-8"))
                    seen.append(state["active"]["sent_count"])
                return super().__call__(action, text=text, count=count)

        manager = self.make_manager(CheckingWorker())
        opened = manager.call_tool(
            "pickle_chat_open", {"topic": "저장 순서", "timeout_seconds": 30, "poll_seconds": 1}
        )
        self.assertTrue(opened["ok"], opened)
        self.assertTrue(seen and all(count == 1 for count in seen), seen)

    def test_unknown_send_keeps_session_and_blocks_duplicate_open(self):
        class UnknownWorker(FakeWorker):
            def __call__(self, action, text=None, count=None, timeout_seconds=None):
                if action == "send":
                    self.sent_texts.append(text)
                    return {"ok": False, "error": "worker timeout", "unknown": True}
                return super().__call__(action, text=text, count=count)

        worker = UnknownWorker()
        manager = self.make_manager(worker)
        opened = manager.call_tool("pickle_chat_open", {"topic": "불명"})
        self.assertTrue(opened["ok"], opened)
        self.assertTrue(opened["send_unknown"])
        again = manager.call_tool("pickle_chat_open", {"topic": "재시도"})
        self.assertFalse(again["ok"])
        self.assertEqual(again["error"], "session_already_open")
        self.assertEqual(len(worker.sent_texts), 1)

    def test_definitive_send_failure_clears_session(self):
        class FlakyWorker(FakeWorker):
            def __init__(self):
                super().__init__()
                self.fail_next_send = True

            def __call__(self, action, text=None, count=None, timeout_seconds=None):
                if action == "send" and self.fail_next_send:
                    self.fail_next_send = False
                    return {"ok": False, "error": "input_not_empty"}
                return super().__call__(action, text=text, count=count)

        manager = self.make_manager(FlakyWorker())
        opened = manager.call_tool("pickle_chat_open", {"topic": "실패"})
        self.assertFalse(opened["ok"])
        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertIsNone(state["active"])
        retry = manager.call_tool(
            "pickle_chat_open", {"topic": "재시도", "timeout_seconds": 30, "poll_seconds": 1}
        )
        self.assertTrue(retry["ok"], retry)


class TestWorkerFiles(unittest.TestCase):
    """_default_worker의 식별자 대조와 임시 파일 정리를 가짜 실행으로 검증한다."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmpdir.name)
        self.starts = 0
        self.captured = {}
        patchers = [
            mock.patch.object(chat_session, "WORKER_DIR", self.dir),
            mock.patch.object(chat_session, "_ensure_worker_task", return_value=True),
            mock.patch.object(chat_session, "_log_worker", lambda line: None),
            mock.patch.object(
                chat_session, "_schedule_late_cleanup", lambda path: None
            ),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        self.tmpdir.cleanup()

    def fake_powershell(self, mode):
        def run(command, timeout=30):
            self.starts += 1
            request = json.loads(
                (self.dir / "request.json").read_text(encoding="utf-8")
            )
            self.captured = request
            if mode == "ok":
                Path(request["result_file"]).write_text(
                    json.dumps(
                        {
                            "ok": True,
                            "action": request["action"],
                            "request_id": request["request_id"],
                            "messages": [],
                        }
                    ),
                    encoding="utf-8",
                )
            elif mode == "wrong_id":
                Path(request["result_file"]).write_text(
                    json.dumps({"ok": True, "request_id": "stale", "messages": ["낡은 답"]}),
                    encoding="utf-8",
                )
            return SimpleNamespace(returncode=0, stderr=b"")

        return run

    def test_request_id_echo_and_files_cleaned(self):
        (self.dir / "result.json").write_text('{"ok": true}', encoding="utf-8")
        with mock.patch.object(
            chat_session, "_run_powershell", self.fake_powershell("ok")
        ):
            result = chat_session._default_worker("read", count=5)
        self.assertTrue(result["ok"], result)
        self.assertEqual(list(self.dir.glob("*.json")), [])

    def test_stale_result_ignored_and_request_tombstoned(self):
        with mock.patch.object(
            chat_session, "_run_powershell", self.fake_powershell("wrong_id")
        ):
            result = chat_session._default_worker(
                "send", text="본문", timeout_seconds=0.6
            )
        self.assertFalse(result["ok"])
        self.assertTrue(result["unknown"])
        tombstone = json.loads((self.dir / "request.json").read_text(encoding="utf-8"))
        self.assertEqual(tombstone["action"], "noop")
        self.assertNotIn("text", tombstone)
        self.assertEqual(list(self.dir.glob("result-*.json")), [])

    def test_send_is_not_restarted(self):
        with mock.patch.object(
            chat_session, "_run_powershell", self.fake_powershell("none")
        ):
            result = chat_session._default_worker(
                "send", text="본문", timeout_seconds=0.6
            )
        self.assertFalse(result["ok"])
        self.assertEqual(self.starts, 1)

    def test_late_result_swept_on_next_call(self):
        with mock.patch.object(
            chat_session, "_run_powershell", self.fake_powershell("none")
        ):
            chat_session._default_worker("read", count=5, timeout_seconds=0.6)
        late = Path(self.captured["result_file"])
        late.write_text('{"ok": true, "messages": ["늦은 본문"]}', encoding="utf-8")
        with mock.patch.object(
            chat_session, "_run_powershell", self.fake_powershell("ok")
        ):
            result = chat_session._default_worker("read", count=5)
        self.assertTrue(result["ok"], result)
        self.assertFalse(late.exists())


if __name__ == "__main__":
    unittest.main()
