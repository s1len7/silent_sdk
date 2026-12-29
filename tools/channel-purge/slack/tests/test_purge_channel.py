"""Slack purge_channel.py 단위 테스트."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import purge_channel as pc  # noqa: E402


class FakeSlackClient:
    def __init__(self, messages, thread_map=None):
        self._messages = messages
        self._thread_map = thread_map or {}
        self.deleted = []

    def history(self, channel_id, limit=100, cursor=None):
        return {"ok": True, "messages": self._messages, "has_more": False}

    def replies(self, channel_id, ts, limit=200, cursor=None):
        return {"ok": True, "messages": self._thread_map.get(ts, []), "has_more": False}

    def delete_message(self, channel_id, ts):
        self.deleted.append((channel_id, ts))


class SlackPurgeTests(unittest.TestCase):
    def test_dry_run_deletes_nothing(self):
        client = FakeSlackClient(
            [{"ts": "100.1", "reply_count": 1}],
            {"100.1": [{"ts": "100.1"}, {"ts": "100.2"}]},
        )
        rc = pc.run_purge(client, "C123", apply=False, log=lambda *_: None)
        self.assertEqual(rc, 0)
        self.assertEqual(client.deleted, [])

    def test_apply_deletes_replies_before_parent(self):
        client = FakeSlackClient(
            [{"ts": "100.1", "reply_count": 2}, {"ts": "200.1", "reply_count": 0}],
            {"100.1": [{"ts": "100.1"}, {"ts": "100.2"}, {"ts": "100.3"}]},
        )
        rc = pc.run_purge(client, "C123", apply=True, log=lambda *_: None)
        self.assertEqual(rc, 0)
        self.assertEqual(
            client.deleted,
            [("C123", "100.2"), ("C123", "100.3"), ("C123", "100.1"), ("C123", "200.1")],
        )


if __name__ == "__main__":
    unittest.main()
