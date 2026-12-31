# Nexus 채팅 로그 영속화(core_chat.py)와 TUI/웹 서버/페이지 연결 테스트.
import importlib.util
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import web.tui_page as tui_page  # noqa: E402
from page_source import page_source  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "monitor_server_chat_log", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-chat-log-token"  # secret-ok


class ChatLogCoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        self.config.write_text(json.dumps({"services": []}), encoding="utf-8")
        self.log_path = self.dir / "tmp" / core.CHAT_LOG_FILENAME

    def test_mask_chat_secrets_patterns(self):
        cases = {
            "http://127.0.0.1:8777/tui?view=nexus&t=SECRET123": "t=***",
            "token=SECRET123": "token=***",
            "Authorization: Bearer SECRET123.abc": "Bearer ***",
            "password: hunter2": "password: ***",
            "api_key=SECRET123": "api_key=***",
            "{\"token\": \"SECRET123\"}": "\"token\": \"***\"",
            "토큰: SECRET123": "토큰: ***",
        }
        for raw, expected in cases.items():
            masked = core.mask_chat_secrets(raw)
            self.assertIn(expected, masked, raw)
            self.assertNotIn("SECRET123", masked, raw)
        # 일반 대화는 그대로 둔다
        plain = "silent> 이 파일 token 개수가 이상해"
        self.assertEqual(core.mask_chat_secrets(plain), plain)

    def test_parse_and_format_lines(self):
        self.assertEqual(core.parse_chat_line("silent> 안녕"),
                         {"role": "user", "who": "silent", "text": "안녕"})
        self.assertEqual(core.parse_chat_line("[sys] 안내")["role"], "system")
        self.assertEqual(core.parse_chat_line("[err] 실패")["role"], "error")
        self.assertEqual(core.parse_chat_line("[agent-bridge.local/junie-lite] 응답")["role"], "assistant")
        self.assertEqual(core.parse_chat_line("agent-bridge.local/junie-lite> 응답")["text"], "응답")
        entry = {"role": "assistant", "who": "model-a", "text": "ok"}
        self.assertEqual(core.format_chat_line(entry), "[model-a] ok")

    def test_append_load_roundtrip_and_file_location(self):
        lines = ["silent> 첫 질문", "[agent-bridge.local/junie-lite] 첫 답", "[sys] 테마 전환: ega"]
        core.chat_log_append(lines, config_path=str(self.config))
        self.assertTrue(self.log_path.is_file())
        self.assertFalse(self.log_path.with_name(self.log_path.name + ".tmp").exists())
        self.assertEqual(core.chat_log_lines(config_path=str(self.config)), lines)
        entries = core.chat_log_load(config_path=str(self.config))
        self.assertEqual(len(entries), 3)
        self.assertEqual([e["role"] for e in entries], ["user", "assistant", "system"])
        for entry in entries:
            self.assertIsInstance(entry["ts"], int)
            self.assertEqual(entry["line"], core.mask_chat_secrets(entry["line"]))
        # JSONL 한 줄에 항목 하나
        raw_lines = self.log_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(raw_lines), 3)
        self.assertTrue(all(isinstance(json.loads(line), dict) for line in raw_lines))

    def test_secrets_are_masked_before_storing(self):
        core.chat_log_append_line(
            "silent> 열어줘 http://127.0.0.1:8777/tui?t=TOPSECRET token=TOPSECRET",
            config_path=str(self.config))
        raw = self.log_path.read_text(encoding="utf-8")
        self.assertNotIn("TOPSECRET", raw)
        loaded = core.chat_log_lines(config_path=str(self.config))
        self.assertEqual(len(loaded), 1)
        self.assertIn("t=***", loaded[0])
        self.assertIn("token=***", loaded[0])

    def test_cap_keeps_last_entries_and_limit_reads_tail(self):
        core.chat_log_append(
            [f"[sys] line {i}" for i in range(core.CHAT_LOG_MAX_ENTRIES + 15)],
            config_path=str(self.config))
        raw_lines = self.log_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(raw_lines), core.CHAT_LOG_MAX_ENTRIES)
        all_lines = core.chat_log_lines(config_path=str(self.config))
        self.assertEqual(all_lines[0], f"[sys] line 15")
        self.assertEqual(all_lines[-1], f"[sys] line {core.CHAT_LOG_MAX_ENTRIES + 14}")
        tail = core.chat_log_lines(limit=3, config_path=str(self.config))
        self.assertEqual(tail, [f"[sys] line {core.CHAT_LOG_MAX_ENTRIES + 12}",
                                f"[sys] line {core.CHAT_LOG_MAX_ENTRIES + 13}",
                                f"[sys] line {core.CHAT_LOG_MAX_ENTRIES + 14}"])
        self.assertEqual(core.chat_log_load(limit=0, config_path=str(self.config)), [])

    def test_corrupt_lines_are_skipped(self):
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.write_text(
            "[sys] 옛 형식 평문\n"
            + json.dumps({"ts": 1, "role": "user", "who": "silent", "text": "ok", "line": "silent> ok"}, ensure_ascii=False) + "\n"
            + "{broken json\n",
            encoding="utf-8")
        self.assertEqual(core.chat_log_lines(config_path=str(self.config)), ["silent> ok"])

    def test_long_entry_is_truncated(self):
        core.chat_log_append_line("silent> " + "가" * (core.CHAT_LOG_ENTRY_TEXT_MAX + 50),
                                  config_path=str(self.config))
        entry = core.chat_log_load(config_path=str(self.config))[0]
        self.assertLessEqual(len(entry["text"]), core.CHAT_LOG_ENTRY_TEXT_MAX + 1)
        self.assertTrue(entry["text"].endswith("…"))


class ChatLogWiringTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        self.config.write_text(json.dumps({"services": []}), encoding="utf-8")

    def test_tui_loads_and_appends_persistent_chat_log(self):
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        self.assertIn("core.chat_log_lines(", src)
        self.assertIn("core.chat_log_append(", src)
        self.assertIn("def append_chat(", src)
        # 직접 chat_log.append(...)로만 대화를 더하던 옛 경로가 남아 있지 않다
        self.assertNotIn("chat_log.extend(chat_done)", src)
        self.assertNotIn("chat_log.extend(r[\"append\"])", src)

    def test_tui_page_add_chat_persists_and_reloads(self):
        tui_page.configure_chat_log(config_path=str(self.config), base_dir=str(HERE))
        self.assertEqual(tui_page.chat_log, [tui_page.CHAT_DEFAULT_LINE])
        tui_page.add_chat("silent> 저장 확인")
        self.assertEqual(tui_page.chat_log[-1], "silent> 저장 확인")
        self.assertTrue((self.dir / "tmp" / core.CHAT_LOG_FILENAME).is_file())
        # 서버 재기동에 해당: 새로 불러와도 최근 대화가 남아 있다
        tui_page.configure_chat_log(config_path=str(self.config), base_dir=str(HERE))
        self.assertEqual(tui_page.chat_log, ["silent> 저장 확인"])

    def test_get_api_chat_returns_persisted_entries_and_limit(self):
        core.chat_log_append(["silent> 하나", "junie> 둘", "silent> token=SECRET"], config_path=str(self.config))
        handler = monitor_server.make_handler(str(self.config), TOKEN, str(self.dir / "auth.json"), 0)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (httpd.shutdown(), httpd.server_close(), thread.join(timeout=5)))
        host, port = httpd.server_address[:2]
        with urllib.request.urlopen("http://%s:%d/api/chat?t=%s" % (host, port, TOKEN), timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
        self.assertEqual([e["line"] for e in data["entries"]], ["silent> 하나", "junie> 둘", "silent> token=***"])
        self.assertEqual(data["entries"][0]["role"], "user")
        self.assertEqual(data["entries"][1]["role"], "assistant")
        with urllib.request.urlopen("http://%s:%d/api/chat?limit=1&t=%s" % (host, port, TOKEN), timeout=5) as resp:
            tail = json.loads(resp.read().decode("utf-8"))
        self.assertEqual(len(tail["entries"]), 1)
        self.assertEqual(tail["entries"][0]["line"], "silent> token=***")

    def test_post_api_chat_persists_user_and_reply_lines(self):
        from unittest import mock
        handler = monitor_server.make_handler(str(self.config), TOKEN, str(self.dir / "auth.json"), 0)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        httpd.daemon_threads = True
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (httpd.shutdown(), httpd.server_close(), thread.join(timeout=5)))
        host, port = httpd.server_address[:2]
        body = json.dumps({"message": "핑"}).encode("utf-8")
        req = urllib.request.Request("http://%s:%d/api/chat?t=%s" % (host, port, TOKEN), data=body,
                                     headers={"Content-Type": "application/json"})
        with mock.patch.object(core, "send_agent_chat",
                               return_value={"reply": "퐁", "model": "agent-bridge.local/junie-lite"}):
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
        stored = core.chat_log_lines(config_path=str(self.config))
        self.assertIn("silent> 핑", stored)
        self.assertIn("agent-bridge.local/junie-lite> 퐁", stored)

    def test_page_loads_history_from_api_and_drops_fake_greeting(self):
        page = page_source()
        self.assertIn("fetch('/api/chat?limit=", page)
        self.assertIn("function chatEntryClass(", page)
        self.assertNotIn("무엇을 도와드릴까요?", page)
        # SS 주입값: 채팅 조회 상한
        html = tui_page.page_html(8777, str(self.config))
        idx = html.index("SS = ") + len("SS = ")
        ss, _ = json.JSONDecoder().raw_decode(html[idx:])
        self.assertEqual(ss["chatMax"], core.CHAT_LOG_DISPLAY_LIMIT)


if __name__ == "__main__":
    unittest.main()
