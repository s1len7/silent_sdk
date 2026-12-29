"""purge_channel.py 테스트. 실제 Discord 없이 가짜 클라이언트로 검증한다."""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import purge_channel as pc


def message(message_id, days_ago=0):
    stamp = datetime.now(timezone.utc) - timedelta(days=days_ago)
    stamp = stamp.isoformat().replace("+00:00", "Z")
    return {"id": str(message_id), "timestamp": stamp}


class FakeClient:
    def __init__(self, pages):
        self.pages = [list(page) for page in pages]
        self.calls = []

    def get_channel_messages(self, channel_id, limit=50, before=None):
        self.calls.append(("get", before))
        return self.pages.pop(0) if self.pages else []

    def request(self, method, path, body=None, max_retries=None):
        self.calls.append((method, path, body))
        return 200, {}


class FailingClient(FakeClient):
    def request(self, method, path, body=None, max_retries=None):
        self.calls.append((method, path, body))
        raise pc.DiscordAPIError(403, "Missing Permissions")


class PaginationTests(unittest.TestCase):
    def test_follows_before_cursor(self):
        client = FakeClient([[message(1), message(2)], [message(3)]])
        pages = list(pc.iter_pages(client, "111", page_size=2, max_messages=0))
        self.assertEqual(len(pages), 2)
        self.assertEqual(pages[0][0]["id"], "1")
        self.assertEqual(pages[1][0]["id"], "3")
        self.assertEqual(client.calls, [("get", None), ("get", "2")])

    def test_max_messages_stops(self):
        client = FakeClient([[message(1), message(2)], [message(3)]])
        pages = list(pc.iter_pages(client, "111", page_size=2, max_messages=2))
        self.assertEqual(len(pages), 1)
        self.assertEqual(len(pages[0]), 2)


class PlanTests(unittest.TestCase):
    def test_recent_goes_bulk_and_old_goes_individual(self):
        recent = [message(1, 0), message(2, 1)]
        old = [message(3, 20)]
        recent_ids, individual_ids = pc._split_batch(recent + old, datetime.now(timezone.utc))
        self.assertEqual([m["id"] for m in recent_ids], ["1", "2"])
        self.assertEqual([m["id"] for m in individual_ids], ["3"])

    def test_chunks_of_100(self):
        items = [message(i) for i in range(150)]
        chunks = list(pc._chunks(items, pc.BULK_LIMIT))
        self.assertEqual([len(c) for c in chunks], [100, 50])


class PurgeTests(unittest.TestCase):
    def test_dry_run_makes_no_delete_requests(self):
        client = FakeClient([[message(1), message(2)]])
        logs = []
        code = pc.run_purge(client, "111", apply=False, log=logs.append)
        self.assertEqual(code, 0)
        self.assertFalse([c for c in client.calls if c[0] in ("POST", "DELETE")])
        self.assertTrue(any("dry-run" in line for line in logs))

    def test_apply_bulk_deletes_recent(self):
        client = FakeClient([[message(1), message(2), message(3)]])
        logs = []
        code = pc.run_purge(client, "111", apply=True, log=logs.append)
        self.assertEqual(code, 0)
        bulk = [c for c in client.calls if c[0] == "POST"]
        self.assertEqual(len(bulk), 1)
        self.assertEqual(bulk[0][2]["messages"], ["1", "2", "3"])

    def test_apply_deletes_old_messages_individually(self):
        client = FakeClient([[message(1, 20), message(2, 30)]])
        logs = []
        code = pc.run_purge(client, "111", apply=True, log=logs.append)
        self.assertEqual(code, 0)
        deletes = [c for c in client.calls if c[0] == "DELETE"]
        self.assertEqual(len(deletes), 2)
        self.assertFalse([c for c in client.calls if c[0] == "POST"])

    def test_mixed_page_splits_bulk_and_individual(self):
        client = FakeClient([[message(1, 0), message(2, 0), message(3, 20)]])
        logs = []
        code = pc.run_purge(client, "111", apply=True, log=logs.append)
        self.assertEqual(code, 0)
        bulk = [c for c in client.calls if c[0] == "POST"]
        deletes = [c for c in client.calls if c[0] == "DELETE"]
        self.assertEqual(len(bulk), 1)
        self.assertEqual(bulk[0][2]["messages"], ["1", "2"])
        self.assertEqual(len(deletes), 1)
        self.assertEqual(deletes[0][1], "/channels/111/messages/3")

    def test_single_recent_message_uses_individual_delete(self):
        client = FakeClient([[message(1, 0)]])
        logs = []
        code = pc.run_purge(client, "111", apply=True, log=logs.append)
        self.assertEqual(code, 0)
        self.assertFalse([c for c in client.calls if c[0] == "POST"])
        deletes = [c for c in client.calls if c[0] == "DELETE"]
        self.assertEqual(len(deletes), 1)
        self.assertEqual(deletes[0][1], "/channels/111/messages/1")

    def test_boundary_near_14_days_uses_individual_delete(self):
        now = datetime.now(timezone.utc)
        near_limit = {"id": "99", "timestamp": (now - timedelta(days=13, hours=23, minutes=30)).isoformat().replace("+00:00", "Z")}
        recent, individual = pc._split_batch([near_limit], now)
        self.assertEqual(recent, [])
        self.assertEqual([m["id"] for m in individual], ["99"])

    def test_failure_returns_nonzero(self):
        client = FailingClient([[message(1)]])
        logs = []
        code = pc.run_purge(client, "111", apply=True, log=logs.append)
        self.assertEqual(code, 1)
        self.assertTrue(any("failed" in line for line in logs))

    def test_max_messages_limits_scan(self):
        client = FakeClient([[message(1), message(2)], [message(3), message(4)]])
        logs = []
        pc.run_purge(client, "111", apply=False, max_messages=3, page_size=2, log=logs.append)
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(len([c for c in client.calls if c[0] == "get"]), 2)


if __name__ == "__main__":
    unittest.main()