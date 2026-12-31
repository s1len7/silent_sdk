"""Unit tests for allowlisted muse_cli_bridge.py."""

import argparse
import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import muse_cli_bridge  # noqa: E402


class TestMuseCliBridge(unittest.TestCase):
    def _ns(self, **kw):
        defaults = {"cmd": "status", "thread": "", "text": "", "title": "", "wait": None, "limit": None}
        defaults.update(kw)
        return argparse.Namespace(**defaults)

    def test_status_and_threads(self):
        self.assertEqual(muse_cli_bridge.build_command(self._ns(cmd="status"), "muse-cli"), ["muse-cli", "status"])
        self.assertEqual(muse_cli_bridge.build_command(self._ns(cmd="threads"), "muse-cli"), ["muse-cli", "threads"])

    def test_allowlist_matches_installed_cli(self):
        """설치본 muse-cli에는 방 목록 명령이 `threads`다. 없는 `chats`를 허용하면 exit 2로 실패한다."""
        self.assertIn("threads", muse_cli_bridge.ALLOWED_CMDS)
        self.assertNotIn("chats", muse_cli_bridge.ALLOWED_CMDS)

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

    def test_subprocess_output_decoded_as_utf8(self):
        """muse-cli의 한글 UTF-8 출력을 cp949 기본 인코딩으로 읽지 않아야 한다."""
        calls = {}
        korean_json = '{"ok": true, "text": "안녕하세요, 팀장님!"}'

        def fake_run(cmd, **kwargs):
            calls["cmd"] = cmd
            calls["kwargs"] = kwargs
            return subprocess.CompletedProcess(cmd, 0, stdout=korean_json, stderr="")

        out = io.StringIO()
        with mock.patch.object(muse_cli_bridge.subprocess, "run", fake_run), \
                mock.patch.object(muse_cli_bridge.shutil, "which", return_value="muse-cli"), \
                contextlib.redirect_stdout(out):
            rc = muse_cli_bridge.main(["--cmd", "status"])

        self.assertEqual(rc, 0)
        self.assertEqual(calls["cmd"], ["muse-cli", "status"])
        self.assertEqual(calls["kwargs"].get("encoding"), "utf-8")
        self.assertEqual(calls["kwargs"].get("errors"), "replace")
        self.assertEqual(out.getvalue(), korean_json)

    def test_korean_utf8_output_forwarded_end_to_end(self):
        """실제 자식 프로세스가 내보낸 UTF-8 한글 출력이 그대로 전달되어야 한다."""
        script = (
            "import sys; "
            "sys.stdout.buffer.write('{\"text\": \"안녕하세요 ✓\"}'.encode('utf-8'))"
        )
        out = io.StringIO()
        with mock.patch.object(
            muse_cli_bridge, "build_command", return_value=[sys.executable, "-c", script]
        ), contextlib.redirect_stdout(out):
            rc = muse_cli_bridge.main(["--cmd", "status"])

        self.assertEqual(rc, 0)
        self.assertEqual(out.getvalue(), '{"text": "안녕하세요 ✓"}')


if __name__ == "__main__":
    unittest.main()
