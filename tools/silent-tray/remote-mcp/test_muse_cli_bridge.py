"""Unit tests for allowlisted muse_cli_bridge.py."""

import argparse
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import muse_cli_bridge  # noqa: E402


class TestMuseCliBridge(unittest.TestCase):
    def _ns(self, **kw):
        defaults = {"cmd": "status", "thread": "", "text": "", "title": "", "wait": None, "limit": None}
        defaults.update(kw)
        return argparse.Namespace(**defaults)

    def test_status_and_chats(self):
        self.assertEqual(muse_cli_bridge.build_command(self._ns(cmd="status"), "muse-cli"), ["muse-cli", "status"])
        self.assertEqual(muse_cli_bridge.build_command(self._ns(cmd="chats"), "muse-cli"), ["muse-cli", "chats"])

    def test_send_with_thread_and_wait(self):
        cmd = muse_cli_bridge.build_command(
            self._ns(cmd="send", thread="abc", text="hello", wait=120),
            "muse-cli",
        )
        self.assertEqual(cmd, ["muse-cli", "send", "--thread", "abc", "hello", "--wait", "120"])

    def test_session_start_requires_title(self):
        with self.assertRaises(ValueError):
            muse_cli_bridge.build_command(self._ns(cmd="session-start"), "muse-cli")
        cmd = muse_cli_bridge.build_command(self._ns(cmd="session-start", title="ha-alarm"), "muse-cli")
        self.assertEqual(cmd, ["muse-cli", "session-start", "--title", "ha-alarm"])


if __name__ == "__main__":
    unittest.main()
