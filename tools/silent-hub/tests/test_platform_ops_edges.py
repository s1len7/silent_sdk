"""platform_ops.py 경계·오류 계약 회귀 테스트.

기존 test_platform_ops.py / test_cross_platform_adapters.py / test_sys_panel.py가
다루지 않는 가장자리만 고정한다.
- 시스템 리소스 헬퍼(_sys_pct·_sys_gb·_sys_disk_target·_shutil_disk_usage·
  _system_resources_psutil 부분 실패)
- 리스닝 포트 파서(_port_from_addr·_parse_ss·_parse_lsof·_parse_posix_netstat)와
  ss→lsof→netstat 폴백 체인
- _ps_quote·_json_or_none·_run_capture·_run·_escape_applescript·_safe_processes·
  _linux_state·_read_plist_label·terminate_process force=False
- macOS launchctl 실패/이미 로드/kickstart 경로, Linux 텍스트 폴백의 잡음 줄과
  crontab 경계
"""
import json
import os
import plistlib
import signal
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import platform_ops  # noqa: E402


class SysResourceHelperEdgeTest(unittest.TestCase):
    def test_sys_pct_clamps_and_rejects_bad_values(self):
        self.assertIsNone(platform_ops._sys_pct(None))
        self.assertIsNone(platform_ops._sys_pct("bad"))
        self.assertIsNone(platform_ops._sys_pct(float("nan")))
        self.assertEqual(platform_ops._sys_pct(-5), 0.0)
        self.assertEqual(platform_ops._sys_pct(150), 100.0)
        self.assertEqual(platform_ops._sys_pct(float("inf")), 100.0)
        self.assertEqual(platform_ops._sys_pct(42.36), 42.4)
        self.assertEqual(platform_ops._sys_pct("50"), 50.0)

    def test_sys_gb_rounds_and_rejects_bad_values(self):
        self.assertIsNone(platform_ops._sys_gb(None))
        self.assertIsNone(platform_ops._sys_gb("bad"))
        self.assertEqual(platform_ops._sys_gb(1024 ** 3), 1.0)
        self.assertEqual(platform_ops._sys_gb(1536 * 1024 ** 2), 1.5)

    def test_sys_disk_target_uses_existing_base_dir_else_root(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(platform_ops._sys_disk_target(td), os.path.abspath(td))
        missing = os.path.join(tempfile.gettempdir(), "no-such-dir-platform-ops-edge")
        self.assertEqual(platform_ops._sys_disk_target(missing),
                         os.path.abspath(os.sep))
        self.assertEqual(platform_ops._sys_disk_target(None), os.path.abspath(os.sep))
        self.assertEqual(platform_ops._sys_disk_target(123), os.path.abspath(os.sep))

    def test_shutil_disk_usage_zero_total_and_failure(self):
        fake = types.SimpleNamespace(total=0, used=0)
        with mock.patch.object(platform_ops.shutil, "disk_usage", return_value=fake):
            self.assertEqual(platform_ops._shutil_disk_usage("/"), (0.0, 0.0, None))
        with mock.patch.object(platform_ops.shutil, "disk_usage",
                               side_effect=OSError("gone")):
            self.assertEqual(platform_ops._shutil_disk_usage("/"), (None, None, None))

    def test_empty_system_resources_has_every_key_none(self):
        empty = platform_ops._empty_system_resources("proc")
        self.assertEqual(set(empty), set(platform_ops.SYSTEM_RESOURCE_KEYS))
        self.assertEqual(empty["source"], "proc")
        for key in platform_ops.SYSTEM_RESOURCE_KEYS:
            if key != "source":
                self.assertIsNone(empty[key], key)

    def test_psutil_resources_partial_failures_leave_only_bad_fields_none(self):
        fake = types.ModuleType("psutil")
        fake.cpu_percent = mock.Mock(side_effect=RuntimeError("no cpu"))
        fake.virtual_memory = mock.Mock(return_value=types.SimpleNamespace(
            total=0, available=0))
        fake.disk_usage = mock.Mock(return_value=types.SimpleNamespace(
            total=10 * 1024 ** 3, used=2 * 1024 ** 3, percent=None))
        fake.boot_time = mock.Mock(side_effect=OSError("no boot time"))
        data = platform_ops._system_resources_psutil(fake, "/")
        self.assertEqual(data["source"], "psutil")
        self.assertIsNone(data["cpu_pct"])
        self.assertEqual(data["ram_total_gb"], 0.0)
        self.assertIsNone(data["ram_pct"])
        self.assertEqual(data["disk_total_gb"], 10.0)
        self.assertEqual(data["disk_used_gb"], 2.0)
        self.assertEqual(data["disk_pct"], 20.0)
        self.assertIsNone(data["uptime_s"])

    def test_get_system_resources_never_raises_when_psutil_explodes(self):
        fake = types.ModuleType("psutil")
        fake.cpu_percent = mock.Mock(side_effect=RuntimeError("x"))
        fake.virtual_memory = mock.Mock(side_effect=RuntimeError("x"))
        fake.disk_usage = mock.Mock(side_effect=RuntimeError("x"))
        fake.boot_time = mock.Mock(side_effect=RuntimeError("x"))
        with mock.patch.object(platform_ops, "_psutil_module", return_value=fake):
            info = platform_ops.get_system_resources()
        self.assertEqual(set(info), set(platform_ops.SYSTEM_RESOURCE_KEYS))
        self.assertEqual(info["source"], "psutil")
        for key in ("cpu_pct", "ram_pct", "disk_pct", "uptime_s"):
            self.assertIsNone(info[key], key)


class PortParsingEdgeTest(unittest.TestCase):
    def test_port_from_addr_variants(self):
        cases = [
            ("127.0.0.1:8777", 8777),
            ("[::]:22", 22),
            ("*:14674", 14674),
            (" [::1]:443 ", 443),
            ("127.0.0.1:", 0),
            ("127.0.0.1:abc", 0),
            ("nocolon", 0),
            ("", 0),
            (None, 0),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(platform_ops._port_from_addr(text), expected)

    def test_parse_ss_skips_short_lines(self):
        text = (
            "LISTEN 0 4096 127.0.0.1:8777 0.0.0.0:*\n"
            "short line\n"
            "\n"
            "LISTEN 0 4096 [::]:443 [::]:*\n"
        )
        self.assertEqual(platform_ops._parse_ss(text), {8777, 443})

    def test_parse_lsof_uses_local_side_of_arrow_and_n_lines(self):
        text = (
            "p123\n"
            "f4\n"
            "n127.0.0.1:8777->127.0.0.1:5000\n"
            "n*:443\n"
            "n\n"
            "not-an-n-line 9999\n"
        )
        self.assertEqual(platform_ops._parse_lsof(text), {8777, 443})

    def test_parse_posix_netstat_supports_dotted_bsd_ports(self):
        text = (
            "Active Internet connections\n"
            "tcp4       0      0  127.0.0.1.8777         *.*                    LISTEN\n"
            "tcp        0      0  0.0.0.0:22             0.0.0.0:*              LISTEN\n"
            "tcp        0      0  127.0.0.1:8777          127.0.0.1:5000         ESTABLISHED\n"
            "udp4       0      0  *.5353                   *.*\n"
        )
        self.assertEqual(platform_ops._parse_posix_netstat(text), {22, 8777})

    def test_listening_port_fallback_chain_ss_lsof_netstat(self):
        calls = []

        def fake_run_capture(cmd, timeout=10):
            calls.append(list(cmd))
            if cmd[0] == "/usr/bin/ss":
                return 0, "", ""
            if cmd[0] == "/usr/bin/lsof":
                return 0, "", ""
            if cmd[0] == "netstat":
                return 0, "tcp 0 0 0.0.0.0:14674 0.0.0.0:* LISTEN\n", ""
            return 127, "", "unexpected"

        def which(name):
            return {"ss": "/usr/bin/ss", "lsof": "/usr/bin/lsof"}.get(name)

        fake_os = types.SimpleNamespace(name="posix")
        with mock.patch.object(platform_ops, "_psutil_module", return_value=None), \
                mock.patch.object(platform_ops, "os", fake_os), \
                mock.patch.object(platform_ops.shutil, "which", side_effect=which), \
                mock.patch.object(platform_ops, "_run_capture", side_effect=fake_run_capture):
            ports = platform_ops.find_listening_ports()
        self.assertEqual(ports, [14674])
        self.assertEqual([c[0] for c in calls],
                         ["/usr/bin/ss", "/usr/bin/lsof", "netstat"])

    def test_listening_port_stops_at_ss_when_it_reports_ports(self):
        calls = []

        def fake_run_capture(cmd, timeout=10):
            calls.append(list(cmd))
            return 0, "LISTEN 0 128 0.0.0.0:22 0.0.0.0:*\n", ""

        fake_os = types.SimpleNamespace(name="posix")
        with mock.patch.object(platform_ops, "_psutil_module", return_value=None), \
                mock.patch.object(platform_ops, "os", fake_os), \
                mock.patch.object(platform_ops.shutil, "which",
                                  return_value="/usr/bin/ss"), \
                mock.patch.object(platform_ops, "_run_capture", side_effect=fake_run_capture):
            self.assertEqual(platform_ops.find_listening_ports(), [22])
        self.assertEqual(len(calls), 1)


class HelperFunctionEdgeTest(unittest.TestCase):
    def test_ps_quote_escapes_single_quotes(self):
        self.assertEqual(platform_ops._ps_quote("a'b"), "'a''b'")
        self.assertEqual(platform_ops._ps_quote(5), "'5'")
        self.assertEqual(platform_ops._ps_quote(""), "''")

    def test_json_or_none_handles_blank_invalid_and_null(self):
        self.assertIsNone(platform_ops._json_or_none(None))
        self.assertIsNone(platform_ops._json_or_none(""))
        self.assertIsNone(platform_ops._json_or_none("   \n"))
        self.assertIsNone(platform_ops._json_or_none("{broken"))
        self.assertIsNone(platform_ops._json_or_none("null"))
        self.assertEqual(platform_ops._json_or_none('[{"a": 1}]'), [{"a": 1}])

    def test_run_capture_converts_oserror_and_timeout_to_127(self):
        for error in (OSError("missing binary"), subprocess.TimeoutExpired("x", 1)):
            with self.subTest(error=type(error).__name__):
                with mock.patch.object(platform_ops.subprocess, "run", side_effect=error):
                    rc, out, err = platform_ops._run_capture(["x"])
                self.assertEqual(rc, 127)
                self.assertEqual(out, "")
                self.assertTrue(err)

    def test_run_returns_empty_string_on_nonzero_exit(self):
        with mock.patch.object(platform_ops, "_run_capture",
                               return_value=(1, "partial", "err")):
            self.assertEqual(platform_ops._run(["cmd"]), "")
        with mock.patch.object(platform_ops, "_run_capture",
                               return_value=(0, "ok", "warn")):
            self.assertEqual(platform_ops._run(["cmd"]), "ok")

    def test_escape_applescript_escapes_backslash_and_quotes(self):
        self.assertEqual(platform_ops._escape_applescript('a"b\\c'),
                         'a\\"b\\\\c')

    def test_safe_processes_swallows_iter_processes_failure(self):
        def boom():
            raise RuntimeError("ps failed")
            yield  # pragma: no cover

        with mock.patch.object(platform_ops, "iter_processes", side_effect=boom):
            self.assertEqual(list(platform_ops._safe_processes()), [])
        with mock.patch.object(platform_ops, "iter_processes",
                               side_effect=lambda: iter([{"pid": 1}])):
            self.assertEqual(list(platform_ops._safe_processes()), [{"pid": 1}])

    def test_linux_state_maps_known_and_unknown_values(self):
        cases = [
            ("active", "Running"),
            ("inactive", "Inactive"),
            ("failed", "Failed"),
            ("activating", "Starting"),
            (" ACTIVE ", "Running"),
            ("", "Unknown"),
            (None, "Unknown"),
            ("weird-state", "Weird-state"),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(platform_ops._linux_state(value), expected)

    def test_read_plist_label_handles_missing_corrupt_and_non_dict(self):
        with tempfile.TemporaryDirectory() as td:
            good = Path(td) / "good.plist"
            with open(good, "wb") as fh:
                plistlib.dump({"Label": "  com.example.good  "}, fh)
            self.assertEqual(platform_ops._read_plist_label(str(good)), "com.example.good")

            bad = Path(td) / "bad.plist"
            bad.write_bytes(b"not a plist")
            self.assertEqual(platform_ops._read_plist_label(str(bad)), "")

            list_plist = Path(td) / "list.plist"
            with open(list_plist, "wb") as fh:
                plistlib.dump(["not", "a", "dict"], fh)
            self.assertEqual(platform_ops._read_plist_label(str(list_plist)), "")

            self.assertEqual(platform_ops._read_plist_label(str(Path(td) / "missing.plist")), "")

    def test_macos_plist_paths_fall_back_to_file_stem_and_ignore_other_files(self):
        with tempfile.TemporaryDirectory() as td:
            Path(td, "notes.txt").write_text("x", encoding="utf-8")
            Path(td, "com.example.nostemlabel.plist").write_bytes(b"broken")
            adapter = platform_ops.MacOSAdapter(launch_agents_dir=td, uid=501)
            paths = adapter._plist_paths()
            self.assertEqual(set(paths), {"com.example.nostemlabel"})
            self.assertTrue(paths["com.example.nostemlabel"].endswith(".plist"))
        missing = platform_ops.MacOSAdapter(
            launch_agents_dir=os.path.join(tempfile.gettempdir(), "no-such-launchagents"),
            uid=501)
        self.assertEqual(missing._plist_paths(), {})

    def test_terminate_process_rejects_bad_pids_and_honours_force_flag(self):
        with mock.patch.object(platform_ops.os, "name", "posix"), \
                mock.patch.object(platform_ops.os, "getpid", return_value=100), \
                mock.patch.object(platform_ops.os, "kill") as kill:
            for bad in ("abc", None, -5, 0, 100):
                with self.subTest(bad=bad):
                    self.assertFalse(platform_ops.terminate_process(bad))
            self.assertTrue(platform_ops.terminate_process(200, force=False))
            self.assertTrue(platform_ops.terminate_process(201, force=True))
        self.assertEqual(kill.call_args_list[0].args,
                         (200, signal.SIGTERM))
        self.assertEqual(kill.call_args_list[1].args,
                         (201, signal.SIGKILL))


class MacOSAdapterEdgeTest(unittest.TestCase):
    def set_up_adapter(self, td):
        return platform_ops.MacOSAdapter(launch_agents_dir=td, uid=501)

    def test_list_when_launchctl_fails_returns_unloaded_plists(self):
        with tempfile.TemporaryDirectory() as td:
            with open(Path(td) / "com.example.agent.plist", "wb") as fh:
                plistlib.dump({"Label": "com.example.agent"}, fh)
            adapter = self.set_up_adapter(td)
            with mock.patch.object(platform_ops, "_run_capture",
                                   return_value=(1, "", "launchctl unavailable")):
                tasks = adapter.list_scheduled_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["name"], "com.example.agent")
        self.assertEqual(tasks[0]["state"], "Unloaded")
        self.assertEqual(tasks[0]["lastExit"], None)

    def test_list_parses_space_separated_rows_and_bad_status(self):
        header = "PID Status Label\n4321 0 com.example.space\n-\tweird\tcom.example.badstatus\n"
        with tempfile.TemporaryDirectory() as td:
            adapter = self.set_up_adapter(td)
            with mock.patch.object(platform_ops, "_run_capture",
                                   return_value=(0, header, "")):
                tasks = {t["name"]: t for t in adapter.list_scheduled_tasks()}
        self.assertEqual(set(tasks), {"com.example.space", "com.example.badstatus"})
        self.assertEqual(tasks["com.example.space"]["state"], "Running")
        self.assertEqual(tasks["com.example.space"]["pid"], 4321)
        self.assertEqual(tasks["com.example.badstatus"]["state"], "Loaded")
        self.assertIsNone(tasks["com.example.badstatus"]["lastExit"])
        self.assertEqual(tasks["com.example.badstatus"]["plist"], "")

    def test_start_task_kickstarts_when_service_already_loaded(self):
        with tempfile.TemporaryDirectory() as td:
            with open(Path(td) / "com.example.agent.plist", "wb") as fh:
                plistlib.dump({"Label": "com.example.agent"}, fh)
            calls = []

            def fake_run(cmd, timeout=10):
                calls.append(list(cmd))
                if cmd[:2] == ["launchctl", "bootstrap"]:
                    return 1, "", "Service already loaded"
                if cmd[:2] == ["launchctl", "kickstart"]:
                    return 0, "", ""
                return 1, "", "unexpected"

            adapter = self.set_up_adapter(td)
            with mock.patch.object(platform_ops, "_run_capture", side_effect=fake_run):
                self.assertEqual(adapter.start_task("com.example.agent"), "started")
        self.assertEqual(calls[1], ["launchctl", "kickstart", "gui/501/com.example.agent"])

    def test_start_task_kickstart_failure_and_total_failure_raise(self):
        with tempfile.TemporaryDirectory() as td:
            with open(Path(td) / "com.example.agent.plist", "wb") as fh:
                plistlib.dump({"Label": "com.example.agent"}, fh)
            adapter = self.set_up_adapter(td)

            def kickstart_fail(cmd, timeout=10):
                if cmd[:2] == ["launchctl", "bootstrap"]:
                    return 1, "", "Service already loaded"
                return 1, "", "kickstart denied"

            with mock.patch.object(platform_ops, "_run_capture", side_effect=kickstart_fail):
                with self.assertRaises(RuntimeError) as ctx:
                    adapter.start_task("com.example.agent")
            self.assertIn("kickstart denied", str(ctx.exception))

            def all_fail(cmd, timeout=10):
                return 1, "bootstrap out", "bootstrap failed"

            with mock.patch.object(platform_ops, "_run_capture", side_effect=all_fail):
                with self.assertRaises(RuntimeError) as ctx:
                    adapter.start_task("com.example.agent")
            self.assertIn("bootstrap failed", str(ctx.exception))

    def test_stop_task_unload_failure_and_already_stopped_variants(self):
        with tempfile.TemporaryDirectory() as td:
            with open(Path(td) / "com.example.agent.plist", "wb") as fh:
                plistlib.dump({"Label": "com.example.agent"}, fh)
            adapter = self.set_up_adapter(td)

            def all_fail(cmd, timeout=10):
                return 1, "", "boom"

            with mock.patch.object(platform_ops, "_run_capture", side_effect=all_fail):
                with self.assertRaises(RuntimeError) as ctx:
                    adapter.stop_task("com.example.agent")
            self.assertIn("boom", str(ctx.exception))

            for text in ("No such process", "service not loaded"):
                with self.subTest(text=text):
                    with mock.patch.object(platform_ops, "_run_capture",
                                           return_value=(1, "", text)):
                        self.assertEqual(adapter.stop_task("com.example.agent"),
                                         "already-stopped")


class LinuxAdapterEdgeTest(unittest.TestCase):
    def test_services_json_skips_bad_items_and_text_fallback_handles_bullets(self):
        bad_json = json.dumps([
            {"load": "loaded", "active": "active"},
            "string-item",
            {"unit": "good.service", "load": "loaded", "active": "active",
             "sub": "running", "description": "Good"},
        ])
        adapter = platform_ops.LinuxAdapter()
        with mock.patch.object(platform_ops, "_run_capture", return_value=(0, bad_json, "")):
            services = adapter._list_services()
        self.assertEqual([s["name"] for s in services], ["good.service"])

        text_out = (
            "● bad.service loaded failed failed Broken Service\n"
            "short line\n"
            "not-a-unit.load loaded active running Other\n"
            "ok.service loaded active running\n"
        )
        calls = []

        def fake_run(cmd, timeout=10):
            calls.append(list(cmd))
            if "--output=json" in cmd:
                return 0, "not json", ""
            return 0, text_out, ""

        with mock.patch.object(platform_ops, "_run_capture", side_effect=fake_run):
            services = adapter._list_services()
        by_name = {s["name"]: s for s in services}
        self.assertEqual(set(by_name), {"bad.service", "ok.service"})
        self.assertEqual(by_name["bad.service"]["state"], "Failed")
        self.assertEqual(by_name["bad.service"]["description"], "Broken Service")
        self.assertEqual(by_name["ok.service"]["description"], "")

    def test_timers_json_and_text_fallback_skip_unmatched(self):
        adapter = platform_ops.LinuxAdapter()
        bad_json = json.dumps([{"activates": "x.service"}, {"unit": "t.timer"}])
        with mock.patch.object(platform_ops, "_run_capture", return_value=(0, bad_json, "")):
            timers = adapter._list_timers()
        self.assertEqual([t["name"] for t in timers], ["t.timer"])

        def fake_run(cmd, timeout=10):
            if "--output=json" in cmd:
                return 1, "", "unsupported"
            return 0, "header line\nnot a timer\nrun.timer run.service\n", ""

        with mock.patch.object(platform_ops, "_run_capture", side_effect=fake_run):
            timers = adapter._list_timers()
        self.assertEqual(len(timers), 1)
        self.assertEqual(timers[0]["name"], "run.timer")
        self.assertEqual(timers[0]["activates"], "run.service")

    def test_cron_skips_short_env_comment_and_empty_commands(self):
        cron = (
            "# comment\n"
            "MAILTO=\"\"\n"
            "1 2 3\n"
            "@reboot\n"
            "@daily /usr/local/bin/daily.sh\n"
            "*/5 * * * * /usr/bin/five.sh\n"
        )
        adapter = platform_ops.LinuxAdapter()
        with mock.patch.object(platform_ops, "_run_capture", return_value=(0, cron, "")):
            tasks = adapter._list_cron()
        self.assertEqual([t["name"] for t in tasks],
                         ["cron:/usr/local/bin/daily.sh", "cron:/usr/bin/five.sh"])
        self.assertEqual(tasks[0]["schedule"], "@daily")
        self.assertEqual(tasks[1]["schedule"], "*/5 * * * *")

    def test_start_stop_error_messages_fall_back_without_stderr(self):
        adapter = platform_ops.LinuxAdapter()
        with mock.patch.object(platform_ops, "_run_capture", return_value=(1, "", "")):
            with self.assertRaises(RuntimeError) as ctx:
                adapter.start_task("svc.service")
        self.assertIn("systemctl start failed: svc.service", str(ctx.exception))
        with mock.patch.object(platform_ops, "_run_capture", return_value=(1, "", "")):
            with self.assertRaises(RuntimeError) as ctx:
                adapter.stop_task("svc.service")
        self.assertIn("systemctl stop failed: svc.service", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
