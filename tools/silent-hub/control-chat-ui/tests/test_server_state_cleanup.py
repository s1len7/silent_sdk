"""control-chat-ui 워커 임시 파일(req/res/launch) 정리 회귀 테스트."""
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402


class WorkerStateCleanupTest(unittest.TestCase):
    def test_prune_worker_state_removes_only_expired_worker_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            old_at = 1_000_000.0
            now = old_at + server.WORKER_STATE_MAX_AGE_SECONDS + 10
            stale = [state / "req-old.json", state / "res-old.json", state / "launch-req-old.vbs"]
            fresh = [state / "req-new.json", state / "res-new.json"]
            other = state / "nested.txt"
            for path in stale:
                path.write_text("{}", encoding="utf-8")
                os.utime(path, (old_at, old_at))
            for path in fresh + [other]:
                path.write_text("{}", encoding="utf-8")
                os.utime(path, (now, now))
            removed = server._prune_worker_state(state, now=now)
            self.assertEqual(removed, 3)
            for path in stale:
                self.assertFalse(path.exists(), path.name)
            for path in fresh + [other]:
                self.assertTrue(path.exists(), path.name)

    def test_cleanup_worker_state_removes_request_result_launcher(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            req = state / "req-token.json"
            res = state / "res-token.json"
            launcher = state / "launch-req-token.vbs"
            for path in (req, res, launcher):
                path.write_text("{}", encoding="utf-8")
            server._cleanup_worker_state(req, res)
            for path in (req, res, launcher):
                self.assertFalse(path.exists(), path.name)

    def test_run_worker_success_removes_temp_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            orig_state = server.STATE_DIR
            server.STATE_DIR = state
            self.addCleanup(setattr, server, "STATE_DIR", orig_state)

            def fake_ensure(request_file, _profile_data):
                request = json.loads(request_file.read_text(encoding="utf-8"))
                Path(request["result_file"]).write_text(
                    json.dumps({"ok": True, "messages": ["hello"]}), encoding="utf-8")

            with mock.patch.object(server, "os", types.SimpleNamespace(name="nt")), \
                    mock.patch.object(server, "ensure_task", side_effect=fake_ensure), \
                    mock.patch.object(server.subprocess, "run",
                                      return_value=mock.Mock(returncode=0)), \
                    mock.patch.object(server.time, "time", return_value=1000.0):
                data = server.run_worker("read", "pickle")
            self.assertTrue(data["ok"])
            self.assertEqual(data["messages"], ["hello"])
            self.assertEqual(list(state.iterdir()), [])

    def test_run_worker_timeout_removes_temp_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            orig_state = server.STATE_DIR
            orig_timeout = server.TIMEOUT_SECONDS
            server.STATE_DIR = state
            server.TIMEOUT_SECONDS = 0
            self.addCleanup(setattr, server, "STATE_DIR", orig_state)
            self.addCleanup(setattr, server, "TIMEOUT_SECONDS", orig_timeout)

            with mock.patch.object(server, "os", types.SimpleNamespace(name="nt")), \
                    mock.patch.object(server, "ensure_task", return_value=None), \
                    mock.patch.object(server.subprocess, "run",
                                      return_value=mock.Mock(returncode=0)), \
                    mock.patch.object(server.time, "time", return_value=1000.0):
                data = server.run_worker("read", "pickle")
            self.assertFalse(data["ok"])
            self.assertIn("timeout", data["error"])
            self.assertEqual(list(state.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
