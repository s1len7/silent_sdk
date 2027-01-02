"""silent-hub 코어의 무음 예외 보강 회귀 테스트(이슈 #128).

조용히 기본값으로 폴백하던 위험한 실패가 stderr 로그 또는 상태 오류 필드로
드러나는지, 의도한 선택적 폴백은 계속 조용히 동작하는지 확인한다.
"""
import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import core_config  # noqa: E402
import core_reason  # noqa: E402
import core_scrcpy  # noqa: E402
import core_status  # noqa: E402
import core_tui_settings  # noqa: E402
import platform_ops  # noqa: E402


def _capture_stderr():
    return contextlib.redirect_stderr(io.StringIO())


class CoreErrorSummaryTest(unittest.TestCase):
    def test_error_summary_masks_secrets(self):
        summary = core_config._error_summary(
            RuntimeError("request failed token=abc123 Bearer super-secret-value"))
        self.assertIn("RuntimeError: request failed", summary)
        self.assertNotIn("abc123", summary)
        self.assertNotIn("super-secret-value", summary)
        self.assertIn("***", summary)

    def test_log_core_failure_writes_masked_line(self):
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            summary = core_config._log_core_failure("demo event", OSError("disk full api_key=xyz987"))
        line = buf.getvalue()
        self.assertIn("[core] demo event failed: OSError: disk full", line)
        self.assertNotIn("xyz987", line)
        self.assertIn("***", line)
        self.assertEqual(summary, line.split("failed: ", 1)[1].strip())

    def test_load_meta_corrupt_config_logs_and_keeps_default_name(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "tray-config.json"
            path.write_text("{broken", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                meta = core_config.load_meta(str(path))
        self.assertEqual(meta["appName"], "silent-hub")
        self.assertIn("[core] config load failed: JSONDecodeError", buf.getvalue())

    def test_monitor_port_failure_logs_and_uses_default(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "tray-config.json"
            path.write_text("{broken", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                port = core.monitor_port(str(path))
        self.assertEqual(port, 8777)
        self.assertIn("[core] monitorPort config failed: JSONDecodeError", buf.getvalue())


class CoreStatusExceptionVisibilityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / "tray-config.json"
        self.config.write_text(json.dumps({"appName": "silent-hub", "services": []}),
                               encoding="utf-8")
        self._saved_cache = copy.deepcopy(core_status._cache)
        self._saved_overview = copy.deepcopy(core_status._overview)
        self._saved_tasks = copy.deepcopy(core_status._tasks)
        self._saved_ssh = copy.deepcopy(core_status._ssh_file_cache)
        self.addCleanup(core_status._cache.update, self._saved_cache)
        self.addCleanup(core_status._overview.update, self._saved_overview)
        self.addCleanup(core_status._tasks.update, self._saved_tasks)
        self.addCleanup(core_status._ssh_file_cache.update, self._saved_ssh)
        core_status._cache.update({"at": 0.0, "data": None})
        core_status._overview.update({"at": 0.0, "data": {"tasks": [], "processes": []},
                                      "refreshing": False, "gen": 0, "stored_gen": 0,
                                      "error": ""})
        core_status._tasks.update({"at": 0.0, "data": {}, "refreshing": False, "error": ""})
        core_status._ssh_file_cache.update({"path": "", "stamp": None, "updated_at": 0,
                                            "devices": []})

    def _wait(self, predicate, timeout=3.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if predicate():
                return True
            time.sleep(0.01)
        return False

    def test_posix_process_listing_failure_logs_and_falls_back(self):
        with mock.patch.object(platform_ops, "iter_processes",
                               side_effect=RuntimeError("ps failed token=abc123")):
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                found = core_status._list_processes_posix(["python"])
        self.assertEqual(found, [])
        self.assertIn("[core] process listing (posix) failed: RuntimeError: ps failed",
                      buf.getvalue())
        self.assertNotIn("abc123", buf.getvalue())

    def test_adapter_task_listing_failure_logs_and_marks_missing(self):
        with mock.patch.object(platform_ops, "get_platform_adapter",
                               side_effect=RuntimeError("launchd failed")):
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                states = core_status._adapter_task_states(["a", "b"])
        self.assertEqual(states, {"a": "Missing", "b": "Missing"})
        self.assertIn("[core] scheduled task listing failed: RuntimeError: launchd failed",
                      buf.getvalue())

    def test_missing_systemctl_is_quiet_optional_fallback(self):
        with mock.patch.object(core_status.subprocess, "run",
                               side_effect=FileNotFoundError("systemctl")):
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                states = core_status._systemd_unit_states(["x.service"])
        self.assertEqual(states, {"x.service": "Missing"})
        self.assertEqual(buf.getvalue(), "")

    def test_systemd_timeout_logs_and_marks_missing(self):
        with mock.patch.object(core_status.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired("systemctl", 10)):
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                states = core_status._systemd_unit_states(["x.service"])
        self.assertEqual(states, {"x.service": "Missing"})
        self.assertIn("[core] systemd unit state (x.service) failed: TimeoutExpired",
                      buf.getvalue())

    def test_scheduled_task_refresh_failure_logs_and_sets_error(self):
        with mock.patch.object(core_status.os, "name", "nt"), \
                mock.patch.object(core_status, "refresh_task_states",
                                  side_effect=RuntimeError("task refresh failed token=abc123")):
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                core_status.task_states([{"task": "t1"}])
                self.assertTrue(self._wait(lambda: not core_status._tasks["refreshing"]))
        self.assertIn("[core] scheduled task refresh failed: RuntimeError: task refresh failed",
                      buf.getvalue())
        self.assertNotIn("abc123", core_status._tasks["error"])
        self.assertIn("***", core_status._tasks["error"])

    def test_ssh_status_corrupt_file_logs_and_surfaces_error(self):
        (self.root / "ssh-status.json").write_text("{broken", encoding="utf-8")
        self.config.write_text(json.dumps({
            "appName": "silent-hub", "services": [],
            "sshStatus": {"file": "ssh-status.json", "staleSeconds": 180},
        }), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            status = core_status.read_ssh_status(str(self.config), base_dir=str(self.root))
        self.assertEqual(status["state"], "none")
        self.assertEqual(status["devices"], [])
        self.assertIn("JSONDecodeError", status["error"])
        self.assertIn("[core] ssh status load failed: JSONDecodeError", buf.getvalue())

    def test_overview_posix_failures_log_and_return_empty_lists(self):
        with mock.patch.object(platform_ops, "get_platform_adapter",
                               side_effect=RuntimeError("adapter boom")), \
                mock.patch.object(platform_ops, "iter_processes",
                                  side_effect=RuntimeError("iter boom")):
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                data = core_status._refresh_overview_posix()
        self.assertEqual(data, {"tasks": [], "processes": []})
        text = buf.getvalue()
        self.assertIn("[core] overview task listing (posix) failed: RuntimeError: adapter boom", text)
        self.assertIn("[core] overview process listing (posix) failed: RuntimeError: iter boom", text)

    def test_overview_force_failure_logs_and_surfaces_status_error(self):
        core_status._overview.update({"data": {"tasks": [{"name": "old"}], "processes": []}})
        with mock.patch.object(core_status, "refresh_overview",
                               side_effect=RuntimeError("overview boom token=abc123")), \
                mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core_status, "task_states", return_value={}):
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                status = core.build_status(str(self.config), force=True,
                                           base_dir=str(self.root), include_overview=True)
        self.assertEqual(status["overview"]["tasks"], [{"name": "old"}])
        errors = {item["source"]: item["error"] for item in status["errors"]}
        self.assertIn("overview", errors)
        self.assertIn("RuntimeError: overview boom", errors["overview"])
        self.assertNotIn("abc123", errors["overview"])
        self.assertIn("***", errors["overview"])
        self.assertIn("[core] overview refresh failed: RuntimeError: overview boom", buf.getvalue())

    def test_build_status_primary_failure_logs_and_surfaces_error(self):
        core_status._tasks["error"] = "RuntimeError: old task refresh error"
        with mock.patch.object(core, "list_processes",
                               side_effect=RuntimeError("proc query failed token=abc123")), \
                mock.patch.object(core_status, "query_system",
                                  side_effect=OSError("fallback failed")), \
                mock.patch.object(core_status, "task_states", return_value={}), \
                mock.patch.object(core_status, "overview",
                                  return_value={"tasks": [], "processes": []}):
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                status = core.build_status(str(self.config), force=True,
                                           base_dir=str(self.root), include_overview=False)
        errors = {item["source"]: item["error"] for item in status["errors"]}
        self.assertIn("status", errors)
        self.assertIn("RuntimeError: proc query failed", errors["status"])
        self.assertNotIn("abc123", errors["status"])
        self.assertIn("***", errors["status"])
        self.assertEqual(errors.get("tasks"), "RuntimeError: old task refresh error")
        self.assertIn("[core] status process/task query failed: RuntimeError: proc query failed",
                      buf.getvalue())

    def test_repo_task_names_corrupt_config_logs_but_missing_config_is_quiet(self):
        self.config.write_text("{broken", encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            names = core_status._repo_task_names(str(self.config))
        self.assertEqual(names, set())
        self.assertIn("[core] task filter config failed: JSONDecodeError", buf.getvalue())

        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            missing = core_status._repo_task_names(str(self.root / "missing.json"))
        self.assertEqual(missing, set())
        self.assertEqual(buf.getvalue(), "")


class CoreReasonExceptionVisibilityTest(unittest.TestCase):
    def setUp(self):
        core_reason._reset_cache()
        self.addCleanup(core_reason._reset_cache)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)

    def test_lookup_failure_is_surfaced_as_error_state(self):
        def bad_which(name):
            raise RuntimeError("lookup failed token=abc123")

        res = core_reason.cached_status(force=True, which=bad_which, home=self.home)
        self.assertFalse(res["ok"])
        self.assertEqual(res["state"], "error")
        self.assertIn("RuntimeError: lookup failed", res["error"])
        self.assertNotIn("abc123", res["error"])
        self.assertIn("***", res["error"])

    def test_oserror_lookup_is_treated_as_missing_fallback(self):
        def denied(name):
            raise PermissionError("denied")

        res = core_reason.list_team(which=denied, home=self.home)
        self.assertFalse(res["ok"])
        self.assertFalse(res["installed"])
        self.assertEqual(res["state"], "missing")


class CoreScrcpyExceptionVisibilityTest(unittest.TestCase):
    def setUp(self):
        core_scrcpy._reset_cache()
        self.addCleanup(core_scrcpy._reset_cache)

    @staticmethod
    def _ok_runner(argv, **kwargs):
        return SimpleNamespace(stdout="Successfully paired to 192.168.0.5:37000\n",
                               stderr="", returncode=0)

    def test_pair_success_state_save_failure_returns_masked_warning(self):
        with mock.patch.object(core_scrcpy, "save_last_pair_target",
                               side_effect=OSError("state write failed token=abc123")):
            res = core_scrcpy.pair_device("192.168.0.5:37000", "123456",
                                          runner=self._ok_runner, adb="/opt/adb")
        self.assertTrue(res["ok"])
        self.assertIn("warning", res)
        self.assertIn("OSError: state write failed", res["warning"])
        self.assertNotIn("abc123", res["warning"])
        self.assertNotIn("123456", str(res))
        self.assertIn("***", res["warning"])

    def test_start_pair_surfaces_state_save_warning_in_status(self):
        with mock.patch.object(core_scrcpy, "save_last_pair_target",
                               side_effect=OSError("disk full")), \
                mock.patch.object(core_scrcpy, "refresh_async", return_value=True):
            started, message = core_scrcpy.start_pair(
                "192.168.0.5:37000", "777888", runner=self._ok_runner, adb="/opt/adb")
            self.assertTrue(started)
            self.assertEqual(message, "페어링 중...")
            deadline = time.time() + 3
            while time.time() < deadline and core_scrcpy.pair_status()["running"]:
                time.sleep(0.01)
        status = core_scrcpy.pair_status()
        self.assertTrue(status["ok"])
        self.assertIn("OSError: disk full", status["warning"])
        self.assertNotIn("777888", str(status))


class CoreVoiceBackendExceptionVisibilityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = Path(self.tmp.name) / "tray-config.json"
        self.config.write_text(json.dumps({
            "services": [{"name": "wakeword@control-chat-ui", "process": "python",
                          "match": "wakeword.py", "port": 0, "task": ""}],
            "voice": {"backend": "builtin"},
        }), encoding="utf-8")

    def test_get_voice_status_surfaces_error_when_both_process_queries_fail(self):
        with mock.patch.object(core, "list_processes",
                               side_effect=RuntimeError("primary token=abc123")), \
                mock.patch.object(core, "query_system",
                                  side_effect=OSError("fallback failed")):
            info = core.get_voice_status(str(self.config))
        self.assertIn("error", info)
        self.assertIn("RuntimeError: primary", info["error"])
        self.assertIn("OSError: fallback failed", info["error"])
        self.assertNotIn("abc123", info["error"])
        self.assertIn("***", info["error"])

    def test_get_voice_status_fallback_success_has_no_error(self):
        with mock.patch.object(core, "list_processes",
                               side_effect=RuntimeError("primary")), \
                mock.patch.object(core, "query_system", return_value=([], {})):
            info = core.get_voice_status(str(self.config))
        self.assertNotIn("error", info)
        self.assertFalse(info["backends"][0]["running"])


class CoreTuiSettingsExceptionVisibilityTest(unittest.TestCase):
    def test_save_chat_height_logs_corrupt_state_and_recovers(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            config = root / "tray-config.json"
            config.write_text("{}", encoding="utf-8")
            state = root / "tmp" / "tui-state.json"
            state.parent.mkdir(parents=True)
            state.write_text("{broken", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                saved = core_tui_settings.save_tui_chat_height(8, config_path=str(config))
            self.assertEqual(saved, 8)
            self.assertIn("[core] tui state load failed: JSONDecodeError", buf.getvalue())
            self.assertEqual(json.loads(state.read_text(encoding="utf-8"))["chatHeight"], 8)

    def test_first_chat_height_save_without_state_file_is_quiet(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            config = root / "tray-config.json"
            config.write_text("{}", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                saved = core_tui_settings.save_tui_chat_height(7, config_path=str(config))
            self.assertEqual(saved, 7)
            self.assertEqual(buf.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
