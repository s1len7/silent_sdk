"""hermes_session 단위 테스트. middleware 호출은 가짜 caller로 대체한다."""

import tempfile
import threading
import unittest
from pathlib import Path

from hermes_session import HermesSessionManager


class FakeCaller:
    """받은 이력 길이를 세어 답하는 가짜 caller. 문맥 누적 검증용."""

    def __init__(self):
        self.calls = []
        self.agents = []
        self.timeouts = []
        self.gate = None  # threading.Event를 넣으면 풀릴 때까지 막힌다
        self.fail_next = False

    def __call__(self, agent, messages, timeout_seconds):
        self.agents.append(agent)
        self.timeouts.append(timeout_seconds)
        self.calls.append([dict(m) for m in messages])
        if self.gate is not None:
            self.gate.wait(timeout=10)
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("fake middleware failure")
        last_user = [m["content"] for m in messages if m["role"] == "user"][-1]
        return f"답({len(messages)}개 이력): {last_user}"


class TestHermesSession(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.state_path = Path(self.tmpdir.name) / "hermes_session.json"
        self.caller = FakeCaller()
        self.manager = HermesSessionManager(state_path=self.state_path, caller=self.caller, allowed_agents={"hermes": 300, "junie": 300, "kilo": 300})

    def tearDown(self):
        self.tmpdir.cleanup()

    def open_session(self):
        result = self.manager.call_tool("hermes_chat_open", {"topic": "시험"})
        self.assertTrue(result["ok"], result)
        return result["session_id"]

    def test_history_accumulates_across_turns(self):
        session_id = self.open_session()
        first = self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "7과 11 중 하나", "timeout_seconds": 5},
        )
        self.assertEqual(first["status"], "done")
        second = self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "방금 숫자에 1 더하기", "timeout_seconds": 5},
        )
        self.assertEqual(second["status"], "done")
        # 두 번째 호출 이력: system + user1 + assistant1 + user2
        roles = [m["role"] for m in self.caller.calls[1]]
        self.assertEqual(roles, ["system", "user", "assistant", "user"])
        self.assertIn("7과 11", self.caller.calls[1][1]["content"])
        self.assertEqual(second["sent_count"], 2)
        self.assertEqual(second["received_count"], 2)

    def test_timeout_then_read_resumes(self):
        session_id = self.open_session()
        self.caller.gate = threading.Event()
        sent = self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "느린 질문", "timeout_seconds": 0},
        )
        self.assertEqual(sent["status"], "pending")
        self.assertTrue(sent["timed_out"])
        read = self.manager.call_tool(
            "hermes_chat_read", {"session_id": session_id, "timeout_seconds": 0}
        )
        self.assertEqual(read["status"], "pending")
        self.caller.gate.set()
        done = self.manager.call_tool(
            "hermes_chat_read", {"session_id": session_id, "timeout_seconds": 5}
        )
        self.assertEqual(done["status"], "done")
        self.assertIn("느린 질문", done["reply"])
        # 마지막 답은 반복해서 읽을 수 있다
        again = self.manager.call_tool(
            "hermes_chat_read", {"session_id": session_id, "timeout_seconds": 0}
        )
        self.assertEqual(again["reply"], done["reply"])
        self.assertEqual(again["turn_id"], done["turn_id"])

    def test_duplicate_send_blocked_while_pending(self):
        session_id = self.open_session()
        self.caller.gate = threading.Event()
        self.manager.call_tool(
            "hermes_chat_send",
            {
                "session_id": session_id,
                "message": "첫 질문",
                "client_turn_id": "turn-1",
                "timeout_seconds": 0,
            },
        )
        blocked = self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "다른 질문", "timeout_seconds": 0},
        )
        self.assertFalse(blocked["ok"])
        self.assertEqual(blocked["error"], "turn_in_progress")
        # 같은 멱등 키 재시도는 재전송 없이 상태만 돌려준다
        retry = self.manager.call_tool(
            "hermes_chat_send",
            {
                "session_id": session_id,
                "message": "첫 질문",
                "client_turn_id": "turn-1",
                "timeout_seconds": 0,
            },
        )
        self.assertEqual(retry["status"], "pending")
        self.caller.gate.set()
        done = self.manager.call_tool(
            "hermes_chat_read", {"session_id": session_id, "timeout_seconds": 5}
        )
        self.assertEqual(done["status"], "done")
        self.assertEqual(len(self.caller.calls), 1)

    def test_close_rejects_pending_and_closed_id_not_reusable(self):
        session_id = self.open_session()
        self.caller.gate = threading.Event()
        self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "질문", "timeout_seconds": 0},
        )
        refused = self.manager.call_tool("hermes_chat_close", {"session_id": session_id})
        self.assertEqual(refused["error"], "turn_in_progress")
        self.caller.gate.set()
        self.manager.call_tool(
            "hermes_chat_read", {"session_id": session_id, "timeout_seconds": 5}
        )
        closed = self.manager.call_tool("hermes_chat_close", {"session_id": session_id})
        self.assertTrue(closed["closed"])
        reused = self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "재사용", "timeout_seconds": 0},
        )
        self.assertEqual(reused["error"], "session_closed")

    def test_single_session_only(self):
        self.open_session()
        second = self.manager.call_tool("hermes_chat_open", {"topic": "다른 주제"})
        self.assertEqual(second["error"], "session_already_open")

    def test_caller_error_keeps_session(self):
        session_id = self.open_session()
        self.caller.fail_next = True
        failed = self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "실패할 질문", "timeout_seconds": 5},
        )
        self.assertEqual(failed["status"], "error")
        self.assertIn("fake middleware failure", failed["error"])
        recovered = self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "다음 질문", "timeout_seconds": 5},
        )
        self.assertEqual(recovered["status"], "done")

    def test_pending_turn_marked_unknown_after_restart(self):
        session_id = self.open_session()
        self.caller.gate = threading.Event()
        self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "재시작 전 질문", "timeout_seconds": 0},
        )
        # 새 매니저 = 브리지 재시작. pending 턴은 unknown이 되고
        # 자동 재전송되지 않는다.
        restarted = HermesSessionManager(state_path=self.state_path, caller=self.caller, allowed_agents={"hermes": 300})
        read = restarted.call_tool(
            "hermes_chat_read", {"session_id": session_id, "timeout_seconds": 0}
        )
        self.assertEqual(read["status"], "unknown")
        self.assertEqual(read["error"], "interrupted_by_restart")
        self.caller.gate.set()
        # 원래 워커가 늦게 끝나도 unknown은 done으로 되돌아가지 않는다
        threading.Event().wait(0.5)
        still = restarted.call_tool(
            "hermes_chat_read", {"session_id": session_id, "timeout_seconds": 0}
        )
        self.assertEqual(still["status"], "unknown")
        # 다음 전송 이력에 실패한 질문이 다시 들어가지 않는다
        self.caller.gate = None
        nxt = restarted.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "새 질문", "timeout_seconds": 5},
        )
        self.assertEqual(nxt["status"], "done")
        sent_contents = [m["content"] for m in self.caller.calls[-1]]
        self.assertNotIn("재시작 전 질문", sent_contents)


    def test_idempotent_retry_after_done_and_conflict(self):
        session_id = self.open_session()
        first = self.manager.call_tool(
            "hermes_chat_send",
            {
                "session_id": session_id,
                "message": "질문",
                "client_turn_id": "k1",
                "timeout_seconds": 5,
            },
        )
        self.assertEqual(first["status"], "done")
        retry = self.manager.call_tool(
            "hermes_chat_send",
            {
                "session_id": session_id,
                "message": "질문",
                "client_turn_id": "k1",
                "timeout_seconds": 0,
            },
        )
        self.assertEqual(retry["reply"], first["reply"])
        self.assertEqual(len(self.caller.calls), 1)
        conflict = self.manager.call_tool(
            "hermes_chat_send",
            {
                "session_id": session_id,
                "message": "다른 질문",
                "client_turn_id": "k1",
                "timeout_seconds": 0,
            },
        )
        self.assertEqual(conflict["error"], "client_turn_id_conflict")
        self.assertEqual(len(self.caller.calls), 1)

    def test_failed_question_excluded_from_next_history(self):
        session_id = self.open_session()
        self.caller.fail_next = True
        self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "실패 질문", "timeout_seconds": 5},
        )
        self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "다음 질문", "timeout_seconds": 5},
        )
        contents = [m["content"] for m in self.caller.calls[-1]]
        self.assertNotIn("실패 질문", contents)
        self.assertIn("다음 질문", contents)

    def test_corrupt_state_fails_closed(self):
        self.state_path.write_text("{broken", encoding="utf-8")
        manager = HermesSessionManager(state_path=self.state_path, caller=self.caller, allowed_agents={"hermes": 300})
        result = manager.call_tool("hermes_chat_open", {"topic": "시험"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "state_corrupt")

    def test_force_close_pending(self):
        session_id = self.open_session()
        self.caller.gate = threading.Event()
        self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "질문", "timeout_seconds": 0},
        )
        closed = self.manager.call_tool(
            "hermes_chat_close", {"session_id": session_id, "force": True}
        )
        self.assertTrue(closed["closed"])
        self.assertTrue(closed["forced"])
        self.caller.gate.set()
        threading.Event().wait(0.3)

    def test_invalid_arguments_rejected(self):
        session_id = self.open_session()
        bad_type = self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": 123, "timeout_seconds": 0},
        )
        self.assertIn("invalid_type", bad_type["error"])
        unknown = self.manager.call_tool(
            "hermes_chat_read",
            {"session_id": session_id, "bogus": 1},
        )
        self.assertIn("unknown_arguments", unknown["error"])
        bad_timeout = self.manager.call_tool(
            "hermes_chat_read",
            {"session_id": session_id, "timeout_seconds": "40"},
        )
        self.assertIn("invalid_type", bad_timeout["error"])


    def test_deep_corrupt_state_fails_closed(self):
        import json as json_module

        self.state_path.write_text(
            json_module.dumps(
                {
                    "active": {
                        "session_id": "abc",
                        "messages": [{}],
                        "turn": "broken",
                    },
                    "closed_ids": [],
                }
            ),
            encoding="utf-8",
        )
        manager = HermesSessionManager(state_path=self.state_path, caller=self.caller, allowed_agents={"hermes": 300})
        result = manager.call_tool(
            "hermes_chat_send",
            {"session_id": "abc", "message": "질문", "timeout_seconds": 0},
        )
        self.assertEqual(result["error"], "state_corrupt")

    def test_pending_turn_expires(self):
        clock = [1000.0]
        manager = HermesSessionManager(
            state_path=self.state_path,
            caller=self.caller,
            allowed_agents={"hermes": 300},
            monotonic=lambda: clock[0],
        )
        opened = manager.call_tool("hermes_chat_open", {})
        session_id = opened["session_id"]
        self.caller.gate = threading.Event()
        manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "느린 질문", "timeout_seconds": 0},
        )
        clock[0] += 2000
        read = manager.call_tool(
            "hermes_chat_read", {"session_id": session_id, "timeout_seconds": 0}
        )
        self.assertEqual(read["status"], "unknown")
        self.assertEqual(read["error"], "turn_expired")
        self.caller.gate.set()
        threading.Event().wait(0.3)

    def test_recent_turn_result_survives_replacements(self):
        session_id = self.open_session()
        replies = []
        turn_ids = []
        for index in range(3):
            result = self.manager.call_tool(
                "hermes_chat_send",
                {
                    "session_id": session_id,
                    "message": f"질문 {index}",
                    "timeout_seconds": 5,
                },
            )
            replies.append(result["reply"])
            turn_ids.append(result["turn_id"])
        first = self.manager._wait_turn(session_id, 0, turn_ids[0])
        self.assertEqual(first["reply"], replies[0])

    def test_worker_save_failure_uses_memory_fallback(self):
        session_id = self.open_session()
        real_save = self.manager._save
        calls = [0]

        def flaky_save(state):
            calls[0] += 1
            if calls[0] == 2:  # 워커 결과 저장만 실패시킨다
                raise OSError("disk full")
            return real_save(state)

        self.manager._save = flaky_save
        sent = self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": session_id, "message": "질문", "timeout_seconds": 5},
        )
        self.assertEqual(sent["status"], "done")
        read = self.manager.call_tool(
            "hermes_chat_read", {"session_id": session_id, "timeout_seconds": 0}
        )
        self.assertEqual(read["status"], "done")


    def test_nested_corrupt_state_fails_closed(self):
        import json as json_module

        base = {
            "session_id": "abc",
            "messages": [],
            "turn": None,
            "sent_count": 0,
            "received_count": 0,
            "client_turns": {},
            "recent_turns": [],
        }
        variants = [
            {"client_turns": {"k": "broken"}},
            {"recent_turns": ["broken"]},
            {"sent_count": "1"},
            {
                "turn": {
                    "status": "pending",
                    "turn_id": "t1",
                    "client_turn_id": ["broken"],
                }
            },
        ]
        for variant in variants:
            active = {**base, **variant}
            self.state_path.write_text(
                json_module.dumps({"active": active, "closed_ids": []}),
                encoding="utf-8",
            )
            manager = HermesSessionManager(
                state_path=self.state_path, caller=self.caller,
                allowed_agents={"hermes": 300},
            )
            result = manager.call_tool(
                "hermes_chat_send",
                {"session_id": "abc", "message": "질문", "timeout_seconds": 0},
            )
            self.assertEqual(result["error"], "state_corrupt", variant)



class TestAgentChatGeneralization(unittest.TestCase):
    """agent_chat_* 일반화: 허용 목록, 별칭, 에이전트별 세션 분리."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.state_path = Path(self.tmpdir.name) / "hermes_session.json"
        self.caller = FakeCaller()
        self.manager = HermesSessionManager(
            state_path=self.state_path,
            caller=self.caller,
            allowed_agents={"hermes": 300, "junie": 300, "kilo": 300},
        )

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_disallowed_agent_rejected_with_allowed_list(self):
        result = self.manager.call_tool("agent_chat_open", {"agent": "nope"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "agent_not_allowed")
        self.assertEqual(result["allowed_agents"], ["hermes", "junie", "kilo"])

    def test_agent_required(self):
        result = self.manager.call_tool("agent_chat_open", {})
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "agent is required")

    def test_hermes_alias_fixed_agent(self):
        result = self.manager.call_tool("hermes_chat_open", {"topic": "별칭"})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["agent"], "hermes")
        sent = self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": result["session_id"], "message": "안녕", "timeout_seconds": 5},
        )
        self.assertEqual(sent["status"], "done")
        self.assertEqual(self.caller.agents, ["hermes"])
        # 별칭으로 연 세션은 agent_chat으로도 같은 세션이다
        dup = self.manager.call_tool("agent_chat_open", {"agent": "hermes"})
        self.assertEqual(dup["error"], "session_already_open")

    def test_sessions_separated_per_agent(self):
        junie = self.manager.call_tool("agent_chat_open", {"agent": "junie"})
        kilo = self.manager.call_tool("agent_chat_open", {"agent": "kilo"})
        self.assertTrue(junie["ok"], junie)
        self.assertTrue(kilo["ok"], kilo)
        self.assertNotEqual(junie["session_id"], kilo["session_id"])
        sent_j = self.manager.call_tool(
            "agent_chat_send",
            {"session_id": junie["session_id"], "message": "준이 질문", "timeout_seconds": 5},
        )
        sent_k = self.manager.call_tool(
            "agent_chat_send",
            {"session_id": kilo["session_id"], "message": "킬로 질문", "timeout_seconds": 5},
        )
        self.assertEqual(sent_j["agent"], "junie")
        self.assertEqual(sent_k["agent"], "kilo")
        self.assertEqual(self.caller.agents, ["junie", "kilo"])
        # 이력이 섞이지 않는다
        kilo_history = [m["content"] for m in self.caller.calls[1]]
        self.assertNotIn("준이 질문", kilo_history)
        closed = self.manager.call_tool(
            "agent_chat_close", {"session_id": junie["session_id"]}
        )
        self.assertTrue(closed["closed"])
        # kilo 세션은 그대로 살아 있다
        read_k = self.manager.call_tool(
            "agent_chat_read", {"session_id": kilo["session_id"], "timeout_seconds": 0}
        )
        self.assertEqual(read_k["status"], "done")

    def test_legacy_state_migrates_to_hermes_session(self):
        import json as _json

        legacy = {
            "active": {
                "session_id": "legacy123",
                "topic": "옛 세션",
                "started_at": "2026-12-29T00:00:00+09:00",
                "messages": [{"role": "user", "content": "옛 질문"}],
                "sent_count": 1,
                "received_count": 0,
                "turn": None,
                "last_turn": None,
                "client_turns": {},
                "recent_turns": [],
            },
            "closed_ids": [],
        }
        self.state_path.write_text(_json.dumps(legacy), encoding="utf-8")
        manager = HermesSessionManager(
            state_path=self.state_path,
            caller=self.caller,
            allowed_agents={"hermes": 300, "junie": 300},
        )
        dup = manager.call_tool("hermes_chat_open", {})
        self.assertEqual(dup["error"], "session_already_open")
        self.assertEqual(dup["session_id"], "legacy123")
        other = manager.call_tool("agent_chat_open", {"agent": "junie"})
        self.assertTrue(other["ok"], other)
    def test_send_rechecks_allowed_agents(self):
        allowed = {"junie": 300}
        manager = HermesSessionManager(
            state_path=self.state_path, caller=self.caller,
            allowed_agents=lambda: dict(allowed),
        )
        opened = manager.call_tool("agent_chat_open", {"agent": "junie"})
        allowed.clear()
        sent = manager.call_tool(
            "agent_chat_send",
            {"session_id": opened["session_id"], "message": "질문", "timeout_seconds": 1},
        )
        self.assertEqual(sent["error"], "agent_not_allowed")
        self.assertEqual(self.caller.calls, [])

    def test_session_limit(self):
        manager = HermesSessionManager(
            state_path=self.state_path, caller=self.caller,
            allowed_agents={f"a{i}": 300 for i in range(5)},
        )
        for i in range(4):
            self.assertTrue(manager.call_tool("agent_chat_open", {"agent": f"a{i}"})["ok"])
        fifth = manager.call_tool("agent_chat_open", {"agent": "a4"})
        self.assertEqual(fifth["error"], "session_limit")
        self.assertEqual(len(fifth["open_sessions"]), 4)

    def test_sessions_and_active_coexist_is_corrupt(self):
        import json as _json

        self.state_path.write_text(
            _json.dumps({"sessions": {}, "active": {"session_id": "x"}, "closed_ids": []}),
            encoding="utf-8",
        )
        result = self.manager.call_tool("agent_chat_open", {"agent": "junie"})
        self.assertEqual(result["error"], "state_corrupt")

    def test_hermes_alias_cannot_touch_other_agent_session(self):
        opened = self.manager.call_tool("agent_chat_open", {"agent": "junie"})
        sent = self.manager.call_tool(
            "hermes_chat_send",
            {"session_id": opened["session_id"], "message": "질문", "timeout_seconds": 1},
        )
        self.assertEqual(sent["error"], "session_agent_mismatch")

    def test_load_enabled_agents_parsing(self):
        import json as _json
        from unittest import mock

        import hermes_session

        with tempfile.TemporaryDirectory() as tmp:
            bridge_dir = Path(tmp) / "agent-bridge"
            bridge_dir.mkdir()
            (bridge_dir / "config.json").write_text(
                _json.dumps({
                    "request_timeout_seconds": 300,
                    "models": {
                        "hermes": {"enabled": True, "timeout_seconds": 1800},
                        "junie": {"enabled": True},
                        "off": {"enabled": False},
                    },
                }),
                encoding="utf-8",
            )
            here = Path(tmp) / "bridge"
            here.mkdir()
            with mock.patch.object(hermes_session, "AGENT_BRIDGE_DIR", bridge_dir), \
                 mock.patch.object(hermes_session, "HERE", here):
                self.assertEqual(
                    hermes_session._load_enabled_agents(),
                    {"hermes": 1800, "junie": 300},
                )
                (here / "config.json").write_text(
                    _json.dumps({"agent_chat_agents": ["junie"]}), encoding="utf-8"
                )
                self.assertEqual(hermes_session._load_enabled_agents(), {"junie": 300})
                (here / "config.json").write_text("{broken", encoding="utf-8")
                with self.assertRaises(Exception):
                    hermes_session._load_enabled_agents()
                (here / "config.json").write_text(
                    _json.dumps({"agent_chat_agents": "junie"}), encoding="utf-8"
                )
                with self.assertRaises(Exception):
                    hermes_session._load_enabled_agents()

    def test_idempotent_retry_survives_agent_disable(self):
        allowed = {"junie": 111}
        manager = HermesSessionManager(
            state_path=self.state_path, caller=self.caller,
            allowed_agents=lambda: dict(allowed),
        )
        opened = manager.call_tool("agent_chat_open", {"agent": "junie"})
        sent = manager.call_tool(
            "agent_chat_send",
            {"session_id": opened["session_id"], "message": "질문",
             "client_turn_id": "k1", "timeout_seconds": 5},
        )
        self.assertEqual(sent["status"], "done")
        self.assertEqual(self.caller.timeouts, [111])
        allowed.clear()
        retry = manager.call_tool(
            "agent_chat_send",
            {"session_id": opened["session_id"], "message": "질문",
             "client_turn_id": "k1", "timeout_seconds": 5},
        )
        self.assertEqual(retry["status"], "done")
        self.assertEqual(len(self.caller.calls), 1)

    def test_failed_messages_pruned(self):
        opened = self.manager.call_tool("agent_chat_open", {"agent": "junie"})
        sid = opened["session_id"]
        for i in range(25):
            self.caller.fail_next = True
            result = self.manager.call_tool(
                "agent_chat_send",
                {"session_id": sid, "message": f"실패 {i}", "timeout_seconds": 5},
            )
            self.assertEqual(result["status"], "error")
        import json as _json

        state = _json.loads(self.state_path.read_text(encoding="utf-8"))
        messages = state["sessions"]["junie"]["messages"]
        self.assertLessEqual(len([m for m in messages if m.get("failed")]), 20)

    def test_hermes_alias_read_close_mismatch(self):
        opened = self.manager.call_tool("agent_chat_open", {"agent": "kilo"})
        sid = opened["session_id"]
        self.assertEqual(
            self.manager.call_tool("hermes_chat_read", {"session_id": sid})["error"],
            "session_agent_mismatch",
        )
        self.assertEqual(
            self.manager.call_tool("hermes_chat_close", {"session_id": sid})["error"],
            "session_agent_mismatch",
        )


if __name__ == "__main__":
    unittest.main()
