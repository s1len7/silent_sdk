"""Unit tests for control-chat-ui profile loading and MCP/CLI routing."""

import importlib.util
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
        self.assertEqual(names, ["chat_status", "chat_inspect", "chat_read", "chat_send"])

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


if __name__ == "__main__":
    unittest.main()
