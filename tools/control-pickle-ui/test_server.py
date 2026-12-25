"""server.py JSON-RPC 처리 단위 테스트. 워커 실행은 가짜로 대체한다."""

import json
import unittest
from unittest.mock import patch

import server


class TestHandle(unittest.TestCase):
    def test_initialize(self):
        res = server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(res["result"]["serverInfo"]["name"], "control-pickle-ui")

    def test_tools_list(self):
        res = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in res["result"]["tools"]]
        self.assertEqual(names, ["pickle_status", "pickle_read", "pickle_send"])

    def test_send_empty_text_rejected(self):
        res = server.handle({
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "pickle_send", "arguments": {"text": "  "}},
        })
        payload = json.loads(res["result"]["content"][0]["text"])
        self.assertFalse(payload["ok"])
        self.assertTrue(res["result"]["isError"])

    def test_status_calls_worker(self):
        with patch.object(server, "run_worker",
                          return_value={"ok": True, "can_send": False}) as mock:
            res = server.handle({
                "jsonrpc": "2.0", "id": 4, "method": "tools/call",
                "params": {"name": "pickle_status", "arguments": {}},
            })
        mock.assert_called_once_with("status")
        payload = json.loads(res["result"]["content"][0]["text"])
        self.assertTrue(payload["ok"])


if __name__ == "__main__":
    unittest.main()
