"""Regression tests for issue #128: silent failures in non-silent-hub tools must be logged or surfaced."""

import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, path: Path, extra_sys_path: Path | None = None):
    if extra_sys_path is not None:
        sys.path.insert(0, str(extra_sys_path))
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(name, None)
            raise
        return module
    finally:
        if extra_sys_path is not None and str(extra_sys_path) in sys.path:
            sys.path.remove(str(extra_sys_path))


class ChannelOpsRetryAfterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = _load_module(
            "channel_ops_under_test", ROOT / "tools" / "channel-ops" / "channel_ops.py"
        )

    def _http_error(self, headers):
        return urllib.error.HTTPError(
            "https://discord.com/api/v10/channels/1/messages", 429, "Too Many Requests", headers, None
        )

    def test_invalid_body_logs_debug_and_uses_retry_after_header(self):
        exc = self._http_error({"Retry-After": "3"})
        with mock.patch.object(self.mod.silent_log, "log") as log_mock:
            self.assertEqual(3.0, self.mod._retry_after(exc, "not-json"))
        self.assertEqual("debug", log_mock.call_args.args[0])
        self.assertIn("retry_after parse failed", log_mock.call_args.args[1])

    def test_invalid_header_logs_debug_and_defaults_to_one_second(self):
        exc = self._http_error({"Retry-After": "bogus"})
        with mock.patch.object(self.mod.silent_log, "log") as log_mock:
            self.assertEqual(1.0, self.mod._retry_after(exc, "{}"))
        levels = [call.args[0] for call in log_mock.call_args_list]
        self.assertEqual(["debug", "debug"], levels)
        self.assertIn("Retry-After header parse failed", log_mock.call_args.args[1])

    def test_valid_body_returns_retry_after_without_logging(self):
        exc = self._http_error({"Retry-After": "9"})
        with mock.patch.object(self.mod.silent_log, "log") as log_mock:
            self.assertEqual(2.5, self.mod._retry_after(exc, json.dumps({"retry_after": 2.5})))
        log_mock.assert_not_called()


class SilentInboxServerLoggingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        for name in ("server.py", "silent_log.py"):
            shutil.copy(ROOT / "devices" / "ds218plus" / "projects" / "silent-inbox" / name, self.dir / name)
        self.mod = _load_module("silent_inbox_server_under_test", self.dir / "server.py")
        self.sessions = self.dir / "sessions.json"
        patcher = mock.patch.object(self.mod, "SESSIONS_FILE", self.sessions)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_missing_sessions_file_returns_empty_without_warning(self):
        with mock.patch.object(self.mod, "log") as log_mock:
            self.assertEqual({}, self.mod.load_sessions())
        log_mock.assert_not_called()

    def test_corrupt_sessions_file_logs_warning_and_returns_empty(self):
        self.sessions.write_text("{not-json", encoding="utf-8")
        with mock.patch.object(self.mod, "log") as log_mock:
            self.assertEqual({}, self.mod.load_sessions())
        log_mock.assert_called_once()
        self.assertEqual("warn", log_mock.call_args.args[0])
        self.assertIn("sessions load failed", log_mock.call_args.args[1])


class AutoUpdateLoggingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = _load_module(
            "auto_update_under_test",
            ROOT / "devices" / "ds218plus" / "scripts" / "auto-update.py",
            extra_sys_path=ROOT / "devices" / "ds218plus" / "scripts",
        )

    def test_missing_state_file_returns_empty_without_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(self.mod, "STATE_FILE", str(Path(tmp) / "missing.json")), \
                    mock.patch.object(self.mod, "log") as log_mock:
                self.assertEqual({}, self.mod.load_state())
        log_mock.assert_not_called()

    def test_corrupt_state_file_logs_warning_and_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            state.write_text("{broken", encoding="utf-8")
            with mock.patch.object(self.mod, "STATE_FILE", str(state)), \
                    mock.patch.object(self.mod, "log") as log_mock:
                self.assertEqual({}, self.mod.load_state())
        log_mock.assert_called_once()
        self.assertEqual(("warn", "state_load_failed"), log_mock.call_args.args)

    def test_health_check_failure_logs_warning(self):
        cfg = {"health_url": "http://localhost:1/", "health_host": "localhost:1"}
        with mock.patch.object(self.mod, "containers", return_value=[]), \
                mock.patch.object(self.mod.urllib.request, "urlopen",
                                  side_effect=OSError("connection refused")), \
                mock.patch.object(self.mod, "log") as log_mock:
            self.assertFalse(self.mod.healthy("demo", cfg, force_fail=True))
        log_mock.assert_called_once()
        self.assertEqual(("warn", "health_check_failed"), log_mock.call_args.args)
        self.assertEqual(cfg["health_url"], log_mock.call_args.kwargs["url"])


if __name__ == "__main__":
    unittest.main()
