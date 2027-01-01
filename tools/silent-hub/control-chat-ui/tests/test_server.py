"""Unit tests for control-chat-ui profile loading and MCP/CLI routing."""

import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

SERVER_PATH = Path(__file__).resolve().parents[1] / "server.py"
SPEC = importlib.util.spec_from_file_location("control_chat_ui_server", SERVER_PATH)
SERVER = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(SERVER)


class ControlChatUiTests(unittest.TestCase):
    def test_list_profiles_contains_pickle_and_muse(self) -> None:
        profiles = SERVER.list_profiles()
        self.assertIn("pickle", profiles)
        self.assertIn("muse", profiles)

    def test_load_profile_valid(self) -> None:
        pickle_prof = SERVER.load_profile("pickle")
        muse_prof = SERVER.load_profile("muse")
        self.assertEqual(pickle_prof["package_name"], "Pickle.Desktop")
        self.assertEqual(muse_prof["package_name"], "Facebook.Muse")

    def test_profiles_declare_session_model(self) -> None:
        allowed = {"single", "main_plus_side", "flat_multi", "messenger"}
        expected = {"pickle": "single", "muse": "main_plus_side", "kakao": "messenger"}
        for name, model in expected.items():
            prof = SERVER.load_profile(name)
            self.assertIn(prof.get("session_model"), allowed, name)
            self.assertEqual(prof["session_model"], model, name)

    def test_load_profile_rejects_traversal(self) -> None:
        with self.assertRaises(ValueError):
            SERVER.load_profile("../pickle")

    def test_load_profile_missing(self) -> None:
        with self.assertRaises(FileNotFoundError):
            SERVER.load_profile("does-not-exist")

    def test_mcp_tools_list(self) -> None:
        resp = SERVER.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert resp is not None
        names = [t["name"] for t in resp["result"]["tools"]]
        self.assertEqual(names, ["chat_status", "chat_inspect", "chat_read", "chat_list_rooms", "chat_select_room", "chat_voice", "chat_send", "chat_ask"])

    def test_call_tool_requires_profile(self) -> None:
        res = SERVER.call_tool("chat_status", {})
        self.assertFalse(res["ok"])
        self.assertIn("profile", res["error"])

    def test_muse_profile_webview2_selectors(self) -> None:
        muse_prof = SERVER.load_profile("muse")
        self.assertTrue(muse_prof.get("webview2"))
        self.assertEqual(muse_prof.get("send_mode"), "uia_patterns")
        row_cfg = muse_prof["chat_row"]
        name_re = re.compile(row_cfg["name_regex"])
        strip_re = re.compile(row_cfg["strip_prefix_regex"])
        for role in ("사용자", "어시스턴트"):
            name = f"{role} 메시지: hello"
            self.assertTrue(name_re.search(name))
            self.assertEqual(strip_re.sub("", name).strip(), "hello")
        self.assertFalse(name_re.search("검색"))
        send_re = muse_prof["send_button"]["name_regex"]
        self.assertTrue(re.search(send_re, "보내기"))
        self.assertFalse(re.search(send_re, "Send message via subagent Launched subagent"))

    def test_muse_profile_group_rules_match_bubbles(self) -> None:
        rules = SERVER.load_profile("muse")["chat_row"].get("group_rules", [])
        self.assertGreaterEqual(len(rules), 2)
        bubble_cls = "hatch-chat-groupable-bubble min-h-[44px] rounded-2xl"
        assistant_cls = "flex flex-col"
        bubble = next(r for r in rules if re.search(r["class_regex"], bubble_cls))
        assistant = next(r for r in rules if re.search(r["class_regex"], assistant_cls))
        self.assertTrue(re.search(bubble["exclude_text_regex"], "나:"))
        self.assertFalse(re.search(bubble["class_regex"], "touch:opacity-100 ms-2 flex"))
        self.assertTrue(re.search(assistant["require_button_name_regex"], "공감하기"))
        self.assertFalse(re.search(assistant["require_button_name_regex"], "검색"))
        self.assertTrue(re.search(assistant["exclude_text_regex"], "209.8k in / 9 out"))
        self.assertFalse(re.search(assistant["exclude_text_regex"], "OK"))

    def test_uia_patterns_send_has_distinct_errors_and_draft_restore(self) -> None:
        worker = (SERVER_PATH.parent / "control_chat_ui.ps1").read_text(encoding="utf-8-sig")
        for text in (
            "input value mismatch",
            "send button missing",
            "send button not enabled",
            "send button not invokable",
            "$originalValue = [string]$vp.Current.Value",
            "$vpRestore.SetValue($originalValue)",
            "retried_setvalue",
            "$vp.SetValue($req.text)\n            $vp.SetValue($req.text)",
            "$vpRestore.SetValue($originalValue)\n                            $vpRestore.SetValue($originalValue)",
            "Chromium replaces DOM nodes on re-render; settle and re-resolve the button before invoking",
            "Minimized WebView2 drops UIA Invoke; restore without activating so the user's window keeps focus",
        ):
            self.assertIn(text, worker)

    def test_pickle_profile_keeps_legacy_send_path(self) -> None:
        pickle_prof = SERVER.load_profile("pickle")
        self.assertNotIn("webview2", pickle_prof)
        self.assertNotIn("send_mode", pickle_prof)

    def test_compact_read_result_bounds_size(self) -> None:
        raw = {"ok": True, "messages": ["가" * 500 for _ in range(25)]}
        compacted = SERVER._compact_read_result(raw)
        self.assertTrue(compacted.get("truncated"))
        self.assertTrue(all(len(m) <= SERVER.MAX_READ_ROW_CHARS + 3 for m in compacted["messages"]))
        self.assertLessEqual(
            len(SERVER.json.dumps(compacted["messages"], ensure_ascii=True)),
            SERVER.MAX_READ_TOTAL_CHARS,
        )



KAKAO_PATH = Path(__file__).resolve().parents[1] / "backends" / "kakao_win32.py"
KAKAO_SPEC = importlib.util.spec_from_file_location("kakao_win32", KAKAO_PATH)
KAKAO = importlib.util.module_from_spec(KAKAO_SPEC)
assert KAKAO_SPEC and KAKAO_SPEC.loader
KAKAO_SPEC.loader.exec_module(KAKAO)


class KakaoBackendTests(unittest.TestCase):
    def test_parse_messages(self) -> None:
        raw = (
            "--------------- 2026년 12월 28일 월요일 ---------------\n"
            "[KB증권] [오후 2:03] 배당금 안내\n"
            "둘째 줄\n"
            "[홍길동] [오후 2:10] 확인했습니다\n"
        )
        msgs = KAKAO.parse_messages(raw)
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["sender"], "KB증권")
        self.assertEqual(msgs[0]["text"], "배당금 안내\n둘째 줄")
        self.assertEqual(KAKAO.format_messages(msgs)[1], "[홍길동] [오후 2:10] 확인했습니다")

    def test_resolve_room_allowlist(self) -> None:
        profile = {"rooms": [{"alias": "kb", "title": "KB증권"}]}
        self.assertEqual(KAKAO.resolve_room(profile, "kb"), "KB증권")
        self.assertEqual(KAKAO.resolve_room(profile, "KB증권"), "KB증권")
        self.assertIsNone(KAKAO.resolve_room(profile, "다른방"))

    def test_send_requires_exact_room(self) -> None:
        res = KAKAO.handle({"action": "send", "profile": {"name": "kakao"}, "text": "hi"})
        self.assertFalse(res["ok"])
        self.assertIn("room is required", res["error"])

    def test_kakao_profile_send_enabled(self) -> None:
        prof = SERVER.load_profile("kakao")
        self.assertEqual(prof.get("backend"), "kakao_win32")
        self.assertIs(prof.get("send_enabled"), True)
        res = SERVER.call_tool("chat_send", {"profile": "kakao", "text": "hi"})
        self.assertFalse(res["ok"])
        self.assertIn("room is required", res["error"])

    def test_task_action_is_hidden_wscript(self) -> None:
        import tempfile

        original_state_dir = SERVER.STATE_DIR
        self.addCleanup(setattr, SERVER, "STATE_DIR", original_state_dir)
        with tempfile.TemporaryDirectory() as tmp:
            SERVER.STATE_DIR = Path(tmp)
            req = Path(tmp) / "req-test.json"
            execute, argument = SERVER._task_action(req, {"backend": "kakao_win32"})
            self.assertEqual(execute, "wscript.exe")
            self.assertNotIn("conhost", argument)
            launcher = Path(tmp) / "launch-req-test.vbs"
            self.assertIn(str(launcher), argument)
            body = launcher.read_text(encoding="utf-8")
            self.assertIn(", 0, True", body)
            self.assertIn("kakao_win32.py", body)

            execute, argument = SERVER._task_action(req, {})
            self.assertEqual(execute, "wscript.exe")
            body = launcher.read_text(encoding="utf-8")
            self.assertIn("-WindowStyle Hidden", body)

    def test_all_showwindow_noactivate_guarded_by_isiconic(self) -> None:
        ps1 = (SERVER_PATH.parent / "control_chat_ui.ps1").read_text(encoding="utf-8-sig")
        lines = ps1.splitlines()
        for i, line in enumerate(lines):
            if "ShowWindow(" in line and ", 4)" in line:
                window = "\n".join(lines[max(0, i - 3):i])
                self.assertIn("IsIconic", window, f"Unguarded ShowWindow(4) at line {i + 1}: {line}")

    def test_ask_and_wait_handles_normalized_echo_and_fallback(self) -> None:
        reads = [
            {"ok": True, "messages": ["이전 메시지"]},
            {"ok": True, "messages": ["이전 메시지", "질문   줄바꿈", "네, 완료했어요"]},
            {"ok": True, "messages": ["이전 메시지", "질문   줄바꿈", "네, 완료했어요"]},
        ]
        orig_run = SERVER.run_worker
        orig_call = SERVER.call_tool
        orig_wait = SERVER._wait_reply_signal
        orig_sig = SERVER._reply_signal
        try:
            SERVER.run_worker = lambda *a, **kw: reads.pop(0)
            SERVER.call_tool = lambda *a, **kw: {"ok": True}
            SERVER._wait_reply_signal = lambda *a, **kw: False
            SERVER._reply_signal = lambda *a, **kw: None
            res = SERVER.ask_and_wait("muse", "질문\n줄바꿈", timeout=5)
            self.assertTrue(res["ok"])
            self.assertTrue(res["reply_done"])
            self.assertEqual(res["reply"], "네, 완료했어요")
        finally:
            SERVER.run_worker = orig_run
            SERVER.call_tool = orig_call
            SERVER._wait_reply_signal = orig_wait
            SERVER._reply_signal = orig_sig

    def test_tray_config_wakeword_task_cleared(self) -> None:
        cfg_path = SERVER_PATH.parent.parent / "tray-config.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        matches = [s for s in cfg.get("services", []) if s.get("name") == "wakeword@control-chat-ui"]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].get("task"), "")


if __name__ == "__main__":
    unittest.main()


    def test_muse_room_button_regex(self) -> None:
        muse_prof = SERVER.load_profile("muse")
        pattern = muse_prof["rooms"]["button_name_regex"].replace("(?<title>", "(?P<title>")
        m = re.match(pattern, "silent-sdk 읽지 않은 채팅 채팅 및 사이드 채팅 열기")
        assert m is not None
        self.assertEqual(m.group("title"), "silent-sdk")
        m2 = re.match(pattern, "메인 채팅 및 사이드 채팅 열기")
        assert m2 is not None
        self.assertEqual(m2.group("title"), "메인")
