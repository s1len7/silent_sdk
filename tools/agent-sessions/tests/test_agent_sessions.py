import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from agent_sessions import (
    ClineAdapter,
    ClaudeAdapter,
    CodexAdapter,
    CopilotAdapter,
    GeminiAdapter,
    HermesAdapter,
    JunieAdapter,
    KiloAdapter,
    KilocodeAdapter,
    OpencodeAdapter,
    _mask_secrets,
)


class HermesTest(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE sessions (id TEXT, source TEXT, model TEXT, title TEXT, started_at REAL, ended_at REAL, message_count INTEGER)")
        con.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, timestamp REAL, tool_name TEXT)")
        con.execute("INSERT INTO sessions VALUES ('s1','local','m1','t',100,200,2)")
        con.execute("INSERT INTO messages (session_id,role,content,timestamp,tool_name) VALUES ('s1','user','hi',100,'')")
        con.execute("INSERT INTO messages (session_id,role,content,timestamp,tool_name) VALUES ('s1','assistant','yo',101,'')")
        con.commit()
        con.close()

    def tearDown(self):
        os.unlink(self.db)

    def test_list_and_read(self):
        a = HermesAdapter(self.db)
        s = a.list_sessions()
        self.assertEqual(s[0].id, "s1")
        self.assertEqual(s[0].message_count, 2)
        m = a.read_session("s1")
        self.assertEqual([x.content for x in m], ["hi", "yo"])

    def test_missing_db(self):
        with self.assertRaises(FileNotFoundError):
            HermesAdapter(self.db + ".nope").list_sessions()


class ClaudeAdapterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.projects = Path(self.tmp.name) / "projects" / "C--test"
        self.projects.mkdir(parents=True)
        self.path = self.projects / "sess-1.jsonl"
        lines = [
            {"type": "user", "timestamp": "2026-01-01T00:00:00Z",
             "message": {"role": "user", "content": [{"type": "text", "text": "hello there"}]}},
            {"type": "assistant", "timestamp": "2026-01-01T00:01:00Z",
             "message": {"role": "assistant", "model": "m1",
                         "content": [{"type": "text", "text": "hi"},
                                     {"type": "tool_use", "name": "Read"}]}},
        ]
        self.path.write_text("\n".join(json.dumps(line, ensure_ascii=False) for line in lines) + "\n",
                            encoding="utf-8")

    def test_list_and_read(self):
        a = ClaudeAdapter(self.projects.parent)
        sessions = a.list_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].id, "sess-1")
        self.assertEqual(sessions[0].message_count, 2)
        self.assertEqual(sessions[0].title, "hello there")
        messages = a.read_session("sess-1")
        self.assertEqual(messages[0].content, "hello there")
        self.assertEqual(messages[1].content, "hi")
        self.assertEqual(messages[1].tool_name, "Read")

    def test_missing_dir(self):
        a = ClaudeAdapter(Path(self.tmp.name) / "nope")
        self.assertEqual(a.list_sessions(), [])


class CodexAdapterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "state_1.sqlite"
        rollout = Path(self.tmp.name) / "rollout.jsonl"
        lines = [
            {"type": "event_msg", "timestamp": "2026-01-01T00:00:00Z",
             "payload": {"type": "item_completed",
                         "item": {"type": "UserMessage",
                                  "content": [{"type": "input_text", "text": "do it"}],
                                  "started_at_ms": 1767225600000}}},
            {"type": "event_msg", "timestamp": "2026-01-01T00:01:00Z",
             "payload": {"type": "item_completed",
                         "item": {"type": "AgentMessage",
                                  "content": [{"type": "input_text", "text": "done"}],
                                  "started_at_ms": 1767225660000}}},
        ]
        rollout.write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE threads (id TEXT, title TEXT, created_at INTEGER, updated_at INTEGER, "
                    "rollout_path TEXT, source TEXT, model_provider TEXT, cwd TEXT)")
        con.execute("INSERT INTO threads VALUES ('t1','task',1767225600000,1767225660000,?,?, 'openai','gpt')",
                    (str(rollout), "cli"))
        con.commit()
        con.close()

    def test_list_and_read(self):
        a = CodexAdapter(self.db, Path(self.tmp.name))
        sessions = a.list_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].id, "t1")
        self.assertEqual(sessions[0].message_count, 2)
        messages = a.read_session("t1")
        self.assertEqual([m.content for m in messages], ["do it", "done"])


class GeminiAdapterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        chats = Path(self.tmp.name) / "tmp" / "proj" / "chats"
        chats.mkdir(parents=True)
        path = chats / "session-1.jsonl"
        lines = [
                    {"sessionId": "sess-9", "startTime": 1767225600000},
                    {"$set": {"something": "metadata"}},
                    {"type": "user", "content": "question", "timestamp": 1767225601000},
                    {"type": "assistant", "content": "answer", "timestamp": 1767225602000},
                ]
        path.write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")

    def test_list_and_read(self):
        a = GeminiAdapter(Path(self.tmp.name) / "tmp")
        sessions = a.list_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].id, "sess-9")
        self.assertEqual(sessions[0].message_count, 2)
        self.assertEqual(sessions[0].started_at, 1767225600.0)
        messages = a.read_session("sess-9")
        self.assertEqual([m.content for m in messages], ["question", "answer"])


class CopilotAdapterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "session-store.db"
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE sessions (id TEXT, summary TEXT, created_at INTEGER, updated_at INTEGER)")
        con.execute("CREATE TABLE turns (turn_index INTEGER, session_id TEXT, user_message TEXT, "
                    "assistant_response TEXT, timestamp INTEGER)")
        con.execute("INSERT INTO sessions VALUES ('s1','summary',1767225600000,1767225660000)")
        con.execute("INSERT INTO turns VALUES (1,'s1','q','a',1767225601000)")
        con.commit()
        con.close()

    def test_list_and_read(self):
        a = CopilotAdapter(self.db)
        sessions = a.list_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].id, "s1")
        self.assertEqual(sessions[0].message_count, 1)
        messages = a.read_session("s1")
        self.assertEqual([(m.role, m.content) for m in messages],
                         [("user", "q"), ("assistant", "a")])


class OpencodeAdapterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "opencode.db"
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE session (id TEXT, title TEXT, directory TEXT, time_created INTEGER)")
        con.execute("CREATE TABLE message (id TEXT, session_id TEXT, data TEXT, time_created INTEGER)")
        con.execute("CREATE TABLE part (message_id TEXT, data TEXT)")
        con.execute("INSERT INTO session VALUES ('s1','title','/tmp',1767225600000)")
        con.execute("INSERT INTO message VALUES ('m1','s1',?,1767225601000)",
                    (json.dumps({"role": "user", "time": {"created": 1767225601000},
                                 "model": {"providerID": "opencode", "modelID": "gpt-x"}}).encode(),))
        con.execute("INSERT INTO message VALUES ('m2','s1',?,1767225602000)",
                    (json.dumps({"role": "assistant", "time": {"created": 1767225602000},
                                 "model": {"providerID": "opencode", "modelID": "gpt-x"}}).encode(),))
        con.execute("INSERT INTO part VALUES ('m1',?)",
                    (json.dumps({"type": "text", "text": "q"}).encode(),))
        con.execute("INSERT INTO part VALUES ('m2',?)",
                    (json.dumps({"type": "text", "text": "a"}).encode(),))
        con.commit()
        con.close()

    def test_list_and_read(self):
        a = OpencodeAdapter(self.db)
        sessions = a.list_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].id, "s1")
        self.assertEqual(sessions[0].model, "opencode/gpt-x")
        messages = a.read_session("s1")
        self.assertEqual([(m.role, m.content) for m in messages], [("user", "q"), ("assistant", "a")])


class KiloAdapterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "kilo.db"
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE session (id TEXT, title TEXT, directory TEXT, time_created INTEGER)")
        con.execute("CREATE TABLE message (id TEXT, session_id TEXT, data TEXT, time_created INTEGER)")
        con.execute("CREATE TABLE part (message_id TEXT, data TEXT)")
        con.execute("INSERT INTO session VALUES ('k1','kilo','/tmp',1767225600000)")
        con.execute("INSERT INTO message VALUES ('m1','k1',?,1767225601000)",
                    (json.dumps({"role": "user", "time": {"created": 1767225601000}}).encode(),))
        con.execute("INSERT INTO part VALUES ('m1',?)",
                    (json.dumps({"type": "text", "text": "kilo prompt"}).encode(),))
        con.commit()
        con.close()

    def test_kilo_and_kilocode_share_schema(self):
        kilo = KiloAdapter(self.db)
        self.assertEqual(kilo.list_sessions()[0].id, "k1")
        self.assertEqual(kilo.read_session("k1")[0].content, "kilo prompt")
        kilo_code = KilocodeAdapter(self.db)
        self.assertEqual(kilo_code.name, "kilocode")
        self.assertEqual(kilo_code.list_sessions()[0].id, "k1")


class ClineAdapterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "sessions.db"
        self.messages = Path(self.tmp.name) / "s1" / "messages.json"
        self.messages.parent.mkdir()
        self.messages.write_text(json.dumps({"messages": [
            {"role": "user", "content": "question", "ts": 1767225601000},
            {"role": "assistant", "content": [{"type": "text", "text": "answer"}], "ts": 1767225602000},
        ]}, ensure_ascii=False), encoding="utf-8")
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE sessions (session_id TEXT, provider TEXT, model TEXT, cwd TEXT, "
                    "started_at INTEGER, ended_at INTEGER, status TEXT, prompt TEXT, messages_path TEXT)")
        con.execute("INSERT INTO sessions VALUES ('s1','api','m1','/tmp',1767225600000,1767225660000,"
                    "'complete','question',?)", (str(self.messages),))
        con.commit()
        con.close()

    def test_list_and_read(self):
        a = ClineAdapter(self.db, Path(self.tmp.name))
        sessions = a.list_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].id, "s1")
        messages = a.read_session("s1")
        self.assertEqual([(m.role, m.content) for m in messages], [("user", "question"), ("assistant", "answer")])


class JunieAdapterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "sessions"
        session = self.root / "session-1"
        (session / "checkpoints").mkdir(parents=True)
        (session / "tasks.json").write_text("[{}]", encoding="utf-8")
        (session / "summary.json").write_text(json.dumps({
            "sessionId": "session-1",
            "taskName": "task",
            "createdAt": 1767225600000,
            "updatedAt": 1767225660000,
            "mainAgent": {"modelUsage": [{"model": "model-x"}]},
        }), encoding="utf-8")
        state = {"lastAgentState": {"observations": [
            {"assistantRequest": {"content": "hello", "toolUses": []},
             "records": []},
            {"assistantRequest": {"content": "", "toolUses": []},
             "records": [{"request": {"name": "issue_description"},
                          "result": {"content": "## ISSUE DESCRIPTION\nthe task"}}]},
        ]}}
        blob = json.dumps(state)
        checkpoint = {
            "agentState": {"event": {"agentEvent": {"blob": blob}}},
        }
        (session / "checkpoints" / "checkpoint.json").write_text(json.dumps(checkpoint), encoding="utf-8")

    def test_list_and_read(self):
        a = JunieAdapter(self.root)
        sessions = a.list_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].id, "session-1")
        self.assertEqual(sessions[0].model, "model-x")
        messages = a.read_session("session-1")
        self.assertIn("hello", [m.content for m in messages])
        self.assertIn("the task", [m.content for m in messages])


class SecretMaskingTest(unittest.TestCase):
    def test_masks_tokens(self):
        # 값은 테스트용 가짜 토큰이며, 실제 비밀값과 구분되도록 조립해서 만든다.
        text = "token=" + "not-a-real-token" + " bearer sk-" + "x" * 24
        masked = _mask_secrets(text)
        self.assertNotIn("not-a-real-token", masked)
        self.assertNotIn("x" * 24, masked)
        self.assertIn("token=***", masked)
        self.assertIn("sk-***", masked)


if __name__ == "__main__":
    unittest.main()