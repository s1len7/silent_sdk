"""회귀 방지: 읽기·전송 결과의 방(room) 표기와 절단 보고 계약을 검사한다.

2026-12-31 사고: `Muse`가 기본 방에서 답했는데 `muse_read`는 화면에 떠 있던 사이드 방을
읽고도 어느 방인지 보고하지 않아, 호출자가 "새 메시지 없음"으로 오독했다.
- 워커는 `room_state`·`room_expected`·`room_mismatch`를 결과에 남겨야 한다.
- 서버는 행/항목을 잘라낼 때 `rows_dropped`·`items_dropped`로 버린 수를 보고해야 한다.
- 잘린 JSON(`...[truncated]`)이 아니라 항상 파싱 가능한 JSON을 내야 한다.
"""

from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
SERVER_PATH = HERE / "server.py"
WORKER_PATH = HERE / "control_chat_ui.ps1"
PROFILE_PATH = HERE / "profiles" / "muse.json"

SPEC = importlib.util.spec_from_file_location("control_chat_ui_server_room", SERVER_PATH)
SERVER = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(SERVER)


class RoomFieldContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.worker = WORKER_PATH.read_text(encoding="utf-8-sig")

    def test_worker_reports_room_state(self) -> None:
        self.assertIn("function Get-RoomState", self.worker)
        self.assertIn("function Update-RoomMetadata", self.worker)
        self.assertIn("room_state", self.worker)
        self.assertIn("room_expected", self.worker)
        self.assertIn("room_mismatch", self.worker)

    def test_worker_detects_side_room_by_default_button(self) -> None:
        # 사이드 방 판정은 프로필의 default_button_name_regex(예: 기본 채팅으로 돌아가기)를 쓴다.
        self.assertIn("default_button_name_regex", self.worker)
        self.assertIn("chat_room", self.worker)

    def test_worker_sets_room_fields_before_saving(self) -> None:
        # 액션 중 방이 바뀔 수 있으므로 Save-Result 직전에 최신 요소로 다시 채운다.
        tail = self.worker[self.worker.rindex("if ($elements) { Update-RoomMetadata") :]
        self.assertIn("Save-Result", tail)

    def test_muse_profile_declares_main_room(self) -> None:
        prof = json.loads(PROFILE_PATH.read_text(encoding="utf-8-sig"))
        self.assertEqual(prof["chat_room"]["mode"], "main")
        self.assertEqual(prof["rooms"]["default_button_name_regex"], "^기본 채팅으로 돌아가기$")


class PayloadTruncationTests(unittest.TestCase):
    def test_read_reports_dropped_rows(self) -> None:
        rows = [("row-%02d-" % i) + "가" * 200 for i in range(40)]
        data = SERVER._compact_read_result({"ok": True, "messages": rows})
        self.assertLess(len(data["messages"]), len(rows))
        self.assertGreater(data["rows_dropped"], 0)
        self.assertTrue(data["truncated"])
        # 최신 행(마지막)은 반드시 남는다.
        self.assertEqual(data["messages"][-1], rows[-1])

    def test_read_no_flags_when_fits(self) -> None:
        rows = ["짧은 답변", "또 다른 답변"]
        data = SERVER._compact_read_result({"ok": True, "messages": rows})
        self.assertEqual(data["messages"], rows)
        self.assertNotIn("rows_dropped", data)
        self.assertNotIn("truncated", data)

    def test_read_reports_char_truncated_rows(self) -> None:
        long_row = "가" * (SERVER.MAX_READ_ROW_CHARS + 50)
        data = SERVER._compact_read_result({"ok": True, "messages": [long_row]})
        self.assertTrue(data["messages"][0].endswith("..."))
        self.assertEqual(data["row_chars_truncated"], 1)

    def test_inspect_payload_stays_valid_json_under_cap(self) -> None:
        items = [
            {"type": "Text", "id": "", "class": "", "name": "어시스턴트 메시지: " + "가" * 60, "enabled": True}
            for _ in range(150)
        ]
        data = SERVER._fit_list_result({"ok": True, "action": "inspect", "items": items}, "items")
        encoded = json.dumps(data, ensure_ascii=True)
        self.assertLessEqual(len(encoded), SERVER.MAX_CLI_ASCII_CHARS)
        json.loads(encoded)  # 파싱 가능해야 한다
        self.assertGreater(data["items_dropped"], 0)
        self.assertTrue(data["truncated"])

    def test_list_rooms_payload_fits(self) -> None:
        rooms = [{"title": "방-" + "가" * 30, "unread": False} for _ in range(80)]
        data = SERVER._fit_list_result({"ok": True, "rooms": rooms}, "rooms")
        self.assertLessEqual(len(json.dumps(data, ensure_ascii=True)), SERVER.MAX_CLI_ASCII_CHARS)
        self.assertGreater(data["items_dropped"], 0)


if __name__ == "__main__":
    unittest.main()
