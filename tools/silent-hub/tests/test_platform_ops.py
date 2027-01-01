"""Tools/silent-hub 크로스플랫폼 어댑터·트레이 런처·README 회귀 테스트.

- platform_ops.get_platform_adapter: nt/darwin/posix 분기와 공통 인터페이스
- MacOSAdapter: launchctl list / plist 파싱, bootstrap·bootout(+load/unload 폴백)
- LinuxAdapter: systemctl --user(JSON·텍스트 폴백) + crontab -l 파싱, start/stop
- psutil 부재 폴백: ps/PowerShell 프로세스 목록, ss/netstat 리스닝 포트, core 매칭
- tray.py: 가짜 pystray로 메뉴를 만들어 core 헬퍼 호출·테마 안전 가드 확인
- README/web README: 신규 기능·교차 플랫폼 절과 현재 웹 탭 목록 확인
"""
import contextlib
import io
import json
import os
import plistlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import platform_ops  # noqa: E402
import tray  # noqa: E402


# --- 가짜 pystray (메뉴 구조만 흉내) ---


class FakeMenuItem:
    def __init__(self, text, action=None, checked=None, radio=False, enabled=True, visible=True):
        self.text = text
        self.action = action
        self.checked = checked
        self.radio = radio
        self.enabled = enabled
        self.visible = visible

    @property
    def children(self):
        return self.action.items if isinstance(self.action, FakeMenu) else []


class FakeMenu:
    SEPARATOR = "-"

    def __init__(self, *items):
        self.items = list(items)

    def find(self, prefix):
        for item in self.items:
            if isinstance(item, FakeMenuItem) and str(item.text).startswith(prefix):
                return item
        raise AssertionError("menu item not found: %s" % prefix)


FAKE_PYSTRAY = types.SimpleNamespace(Menu=FakeMenu, MenuItem=FakeMenuItem)


def _write_plist(directory, label):
    path = Path(directory) / (label + ".plist")
    with open(path, "wb") as fh:
        plistlib.dump({"Label": label, "ProgramArguments": ["/bin/true"]}, fh)
    return str(path)


class GetPlatformAdapterTest(unittest.TestCase):
    def test_os_name_dispatch(self):
        self.assertIsInstance(platform_ops.get_platform_adapter("nt"), platform_ops.WindowsAdapter)
        self.assertIsInstance(platform_ops.get_platform_adapter("darwin"), platform_ops.MacOSAdapter)
        self.assertIsInstance(platform_ops.get_platform_adapter("posix"), platform_ops.LinuxAdapter)
        self.assertIsInstance(platform_ops.get_platform_adapter("linux"), platform_ops.LinuxAdapter)
        self.assertEqual(platform_ops.get_platform_adapter("nt").name, "windows")
        self.assertEqual(platform_ops.get_platform_adapter("darwin").name, "macos")
        self.assertEqual(platform_ops.get_platform_adapter("posix").name, "linux")

    def test_common_interface(self):
        for os_name in ("nt", "darwin", "posix"):
            adapter = platform_ops.get_platform_adapter(os_name)
            self.assertTrue(adapter.name)
            for method in ("list_scheduled_tasks", "start_task", "stop_task"):
                self.assertTrue(callable(getattr(adapter, method)), method)

    def test_core_reexports_platform_ops(self):
        # core.py 얇은 연결: 같은 함수 객체를 재노출한다
        self.assertIs(core.get_platform_adapter, platform_ops.get_platform_adapter)
        self.assertIs(core.iter_processes, platform_ops.iter_processes)
        self.assertIs(core.find_listening_ports, platform_ops.find_listening_ports)
        self.assertIs(core.has_psutil, platform_ops.has_psutil)
        self.assertIsInstance(core.get_platform_adapter("posix"), platform_ops.LinuxAdapter)


class WindowsAdapterTest(unittest.TestCase):
    def test_list_scheduled_tasks_parses_powershell_json(self):
        payload = json.dumps([{"name": "silent-hub", "state": "Running", "path": "\\"}])
        with mock.patch.object(platform_ops, "_run_ps", return_value=payload) as run:
            tasks = platform_ops.WindowsAdapter().list_scheduled_tasks()
        self.assertTrue(run.called)
        self.assertEqual(tasks, [{"name": "silent-hub", "state": "Running", "path": "\\"}])

    def test_single_object_json_is_wrapped(self):
        payload = json.dumps({"name": "only-one", "state": "Ready", "path": "\\"})
        with mock.patch.object(platform_ops, "_run_ps", return_value=payload):
            tasks = platform_ops.WindowsAdapter().list_scheduled_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["name"], "only-one")

    def test_start_task_delegates_to_powershell(self):
        with mock.patch.object(platform_ops, "_run_ps", return_value="started") as run:
            self.assertEqual(platform_ops.WindowsAdapter().start_task("T1"), "started")
        script = run.call_args[0][0]
        self.assertIn("Start-ScheduledTask", script)
        self.assertIn("'T1'", script)
        self.assertIn("Enable-ScheduledTask", script)

    def test_stop_task_quotes_name(self):
        with mock.patch.object(platform_ops, "_run_ps", return_value="stopped") as run:
            self.assertEqual(platform_ops.WindowsAdapter().stop_task("a'b"), "stopped")
        self.assertIn("Stop-ScheduledTask -TaskName 'a''b'", run.call_args[0][0])


class MacOSAdapterTest(unittest.TestCase):
    def test_list_parses_launchctl_list_and_plists(self):
        with tempfile.TemporaryDirectory() as td:
            _write_plist(td, "com.example.agent")
            _write_plist(td, "com.example.unloaded")
            out = "PID\tStatus\tLabel\n1234\t0\tcom.example.agent\n-\t78\tcom.example.idle\n"

            def fake_run(cmd, timeout=10):
                if cmd[:2] == ["launchctl", "list"]:
                    return 0, out, ""
                return 127, "", "unexpected"

            adapter = platform_ops.MacOSAdapter(launch_agents_dir=td, uid=501)
            with mock.patch.object(platform_ops, "_run_capture", side_effect=fake_run):
                tasks = {t["name"]: t for t in adapter.list_scheduled_tasks()}
        self.assertEqual(set(tasks), {"com.example.agent", "com.example.idle", "com.example.unloaded"})
        self.assertEqual(tasks["com.example.agent"]["state"], "Running")
        self.assertEqual(tasks["com.example.agent"]["pid"], 1234)
        self.assertEqual(tasks["com.example.agent"]["lastExit"], 0)
        self.assertTrue(tasks["com.example.agent"]["plist"].endswith("com.example.agent.plist"))
        self.assertEqual(tasks["com.example.idle"]["state"], "Loaded")
        self.assertEqual(tasks["com.example.idle"]["pid"], 0)
        self.assertEqual(tasks["com.example.idle"]["lastExit"], 78)
        self.assertEqual(tasks["com.example.unloaded"]["state"], "Unloaded")
        self.assertTrue(tasks["com.example.unloaded"]["plist"].endswith("com.example.unloaded.plist"))

    def test_start_task_uses_bootstrap_with_uid(self):
        with tempfile.TemporaryDirectory() as td:
            plist = _write_plist(td, "com.example.agent")
            calls = []

            def fake_run(cmd, timeout=10):
                calls.append(cmd)
                return 0, "", ""

            adapter = platform_ops.MacOSAdapter(launch_agents_dir=td, uid=501)
            with mock.patch.object(platform_ops, "_run_capture", side_effect=fake_run):
                self.assertEqual(adapter.start_task("com.example.agent"), "started")
            self.assertEqual(calls[0], ["launchctl", "bootstrap", "gui/501", plist])

    def test_start_task_falls_back_to_load(self):
        with tempfile.TemporaryDirectory() as td:
            plist = _write_plist(td, "com.example.agent")
            calls = []

            def fake_run(cmd, timeout=10):
                calls.append(cmd)
                if cmd[:2] == ["launchctl", "bootstrap"]:
                    return 1, "", "Unrecognized subcommand"
                if cmd[:2] == ["launchctl", "load"]:
                    return 0, "", ""
                return 1, "", "unexpected"

            adapter = platform_ops.MacOSAdapter(launch_agents_dir=td, uid=501)
            with mock.patch.object(platform_ops, "_run_capture", side_effect=fake_run):
                self.assertEqual(adapter.start_task("com.example.agent"), "started")
            self.assertEqual(calls[1], ["launchctl", "load", "-w", plist])

    def test_start_task_missing_plist_raises(self):
        with tempfile.TemporaryDirectory() as td:
            adapter = platform_ops.MacOSAdapter(launch_agents_dir=td, uid=501)
            with self.assertRaises(RuntimeError):
                adapter.start_task("com.example.missing")

    def test_stop_task_uses_bootout_and_unload_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            plist = _write_plist(td, "com.example.agent")
            adapter = platform_ops.MacOSAdapter(launch_agents_dir=td, uid=501)

            seen = []

            def ok_run(cmd, timeout=10):
                seen.append(cmd)
                return 0, "", ""

            with mock.patch.object(platform_ops, "_run_capture", side_effect=ok_run):
                self.assertEqual(adapter.stop_task("com.example.agent"), "stopped")
            self.assertEqual(seen[0], ["launchctl", "bootout", "gui/501/com.example.agent"])

            fallback = []

            def fallback_run(cmd, timeout=10):
                fallback.append(cmd)
                if cmd[:2] == ["launchctl", "bootout"]:
                    return 1, "", "unknown error"
                return 0, "", ""

            with mock.patch.object(platform_ops, "_run_capture", side_effect=fallback_run):
                self.assertEqual(adapter.stop_task("com.example.agent"), "stopped")
            self.assertEqual(fallback[1], ["launchctl", "unload", "-w", plist])

            with mock.patch.object(platform_ops, "_run_capture", return_value=(1, "", "Could not find service")):
                self.assertEqual(adapter.stop_task("com.example.agent"), "already-stopped")


class LinuxAdapterTest(unittest.TestCase):
    SERVICES_JSON = json.dumps([
        {"unit": "agent-bridge.service", "load": "loaded", "active": "active",
         "sub": "running", "description": "Agent Bridge"},
        {"unit": "old.service", "load": "loaded", "active": "inactive",
         "sub": "dead", "description": "Old"},
        {"unit": "broken.service", "load": "loaded", "active": "failed",
         "sub": "failed", "description": "Broken"},
    ])
    TIMERS_JSON = json.dumps([
        {"unit": "backup.timer", "activates": "backup.service", "next": "n/a", "last": "n/a"},
    ])
    CRON_TEXT = (
        "# comment\n"
        "MAILTO=\"\"\n"
        "0 3 * * * /usr/local/bin/backup.sh\n"
        "@reboot /usr/bin/foo --bar\n"
    )

    def _fake_run(self, responses):
        def fake(cmd, timeout=10):
            key = tuple(cmd)
            if key in responses:
                return responses[key]
            for prefix, result in responses.items():
                if tuple(cmd[:len(prefix)]) == prefix:
                    return result
            return 127, "", "unexpected: %r" % (cmd,)
        return fake

    def test_list_parses_systemctl_json_and_crontab(self):
        responses = {
            ("systemctl", "--user", "list-units"): (0, self.SERVICES_JSON, ""),
            ("systemctl", "--user", "list-timers"): (0, self.TIMERS_JSON, ""),
            ("crontab", "-l"): (0, self.CRON_TEXT, ""),
        }
        with mock.patch.object(platform_ops, "_run_capture", side_effect=self._fake_run(responses)):
            tasks = platform_ops.LinuxAdapter().list_scheduled_tasks()
        by_name = {t["name"]: t for t in tasks}
        self.assertEqual(by_name["agent-bridge.service"]["state"], "Running")
        self.assertEqual(by_name["agent-bridge.service"]["kind"], "service")
        self.assertEqual(by_name["old.service"]["state"], "Inactive")
        self.assertEqual(by_name["broken.service"]["state"], "Failed")
        self.assertEqual(by_name["backup.timer"]["state"], "Timer")
        self.assertEqual(by_name["backup.timer"]["activates"], "backup.service")
        self.assertEqual(by_name["cron:/usr/local/bin/backup.sh"]["state"], "Cron")
        self.assertEqual(by_name["cron:/usr/local/bin/backup.sh"]["schedule"], "0 3 * * *")
        self.assertEqual(by_name["cron:/usr/bin/foo --bar"]["schedule"], "@reboot")
        self.assertFalse(any(name.startswith("cron:MAILTO") for name in by_name))

    def test_list_falls_back_to_text_output(self):
        units_text = (
            "agent-bridge.service loaded active running Agent Bridge\n"
            "old.service loaded inactive dead Old\n"
        )
        timers_text = "Thu 2026-01-01 00:00:00 KST 1h left n/a n/a backup.timer backup.service\n"
        responses = {
            ("systemctl", "--user", "list-units"): (1, "", "unrecognized option '--output'"),
            ("systemctl", "--user", "list-timers"): (1, "", "unrecognized option '--output'"),
            ("systemctl", "--user"): (0, "", ""),
            ("crontab", "-l"): (1, "", "no crontab for user"),
        }

        def fake(cmd, timeout=10):
            key = tuple(cmd)
            if key == ("systemctl", "--user", "list-units", "--type=service", "--all", "--output=json"):
                return responses[("systemctl", "--user", "list-units")]
            if key == ("systemctl", "--user", "list-timers", "--all", "--output=json"):
                return responses[("systemctl", "--user", "list-timers")]
            if "--no-legend" in cmd and "list-units" in cmd:
                return 0, units_text, ""
            if "--no-legend" in cmd and "list-timers" in cmd:
                return 0, timers_text, ""
            if cmd[:2] == ["crontab", "-l"]:
                return 1, "", "no crontab for user"
            return 127, "", "unexpected: %r" % (cmd,)

        with mock.patch.object(platform_ops, "_run_capture", side_effect=fake):
            tasks = platform_ops.LinuxAdapter().list_scheduled_tasks()
        by_name = {t["name"]: t for t in tasks}
        self.assertEqual(by_name["agent-bridge.service"]["state"], "Running")
        self.assertEqual(by_name["old.service"]["state"], "Inactive")
        self.assertEqual(by_name["backup.timer"]["activates"], "backup.service")
        self.assertFalse(any(t["kind"] == "cron" for t in tasks))

    def test_start_stop_use_systemctl_user(self):
        calls = []

        def fake(cmd, timeout=10):
            calls.append(list(cmd))
            return 0, "", ""

        adapter = platform_ops.LinuxAdapter()
        with mock.patch.object(platform_ops, "_run_capture", side_effect=fake):
            self.assertEqual(adapter.start_task("agent-bridge.service"), "started")
            self.assertEqual(adapter.stop_task("agent-bridge.service"), "stopped")
        self.assertEqual(calls[0], ["systemctl", "--user", "start", "agent-bridge.service"])
        self.assertEqual(calls[1], ["systemctl", "--user", "stop", "agent-bridge.service"])

    def test_start_stop_errors_and_cron_rejected(self):
        adapter = platform_ops.LinuxAdapter()
        with mock.patch.object(platform_ops, "_run_capture", return_value=(1, "", "Unit not found")):
            with self.assertRaises(RuntimeError):
                adapter.start_task("missing.service")
        with self.assertRaises(ValueError):
            adapter.start_task("cron:/bin/true")
        with self.assertRaises(ValueError):
            adapter.stop_task("cron:/bin/true")


class PsutilFallbackTest(unittest.TestCase):
    def test_has_psutil_tracks_module_presence(self):
        with mock.patch.object(platform_ops, "_psutil_module", return_value=None):
            self.assertFalse(platform_ops.has_psutil())
        with mock.patch.object(platform_ops, "_psutil_module", return_value=object()):
            self.assertTrue(platform_ops.has_psutil())

    def test_iter_processes_uses_psutil_when_available(self):
        def process_iter(attrs, ad_value=None):
            # 실제 psutil처럼 .info 딕셔너리를 가진 Process 객체를 돌려준다
            return [
                types.SimpleNamespace(info={"pid": 10, "name": "python.exe", "cmdline": ["python", "tray.py"]}),
                types.SimpleNamespace(info={"pid": 11, "name": "node.exe", "cmdline": ""}),
            ]

        fake_ps = types.SimpleNamespace(process_iter=process_iter)
        with mock.patch.object(platform_ops, "_psutil_module", return_value=fake_ps):
            procs = list(platform_ops.iter_processes())
        self.assertEqual(procs, [
            {"pid": 10, "name": "python.exe", "cmd": "python tray.py"},
            {"pid": 11, "name": "node.exe", "cmd": ""},
        ])

    def test_psutil_processes_match_core_service(self):
        # psutil 결과 모양이 core.find_matches(명령줄 매칭)와 그대로 호환된다
        def process_iter(attrs, ad_value=None):
            return [
                types.SimpleNamespace(info={"pid": 10, "name": "python.exe",
                                            "cmdline": ["python", "agent-bridge\\middleware.py", "--config", "x"]}),
                types.SimpleNamespace(info={"pid": 12, "name": "node.exe", "cmdline": ["node", "other.js"]}),
            ]

        fake_ps = types.SimpleNamespace(process_iter=process_iter)
        with mock.patch.object(platform_ops, "_psutil_module", return_value=fake_ps):
            procs = list(platform_ops.iter_processes())
        svc = {"name": "agent-bridge", "process": "pythonw", "match": "middleware", "port": 14674}
        matches = core.find_matches(svc, procs)
        self.assertEqual([m["pid"] for m in matches], [10])

    def test_iter_processes_falls_back_to_ps_without_psutil(self):
        ps_out = "  101 python3   python3 tray.py\n  202 bash      -bash\n"

        def fake_run(cmd, timeout=10):
            self.assertEqual(cmd[0], "ps")
            return 0, ps_out, ""

        fake_os = types.SimpleNamespace(name="posix", path=os.path)
        with mock.patch.object(platform_ops, "_psutil_module", return_value=None), \
                mock.patch.object(platform_ops, "os", fake_os), \
                mock.patch.object(platform_ops, "_run_capture", side_effect=fake_run):
            procs = list(platform_ops.iter_processes())
        self.assertEqual(procs, [
            {"pid": 101, "name": "python3", "cmd": "python3 tray.py"},
            {"pid": 202, "name": "bash", "cmd": "-bash"},
        ])

    def test_iter_processes_falls_back_to_powershell_on_windows(self):
        payload = json.dumps([{"pid": 5, "name": "pythonw.exe", "cmd": "pythonw tray.py"}])
        fake_os = types.SimpleNamespace(name="nt", path=os.path)
        with mock.patch.object(platform_ops, "_psutil_module", return_value=None), \
                mock.patch.object(platform_ops, "os", fake_os), \
                mock.patch.object(platform_ops, "_run_ps", return_value=payload):
            procs = list(platform_ops.iter_processes())
        self.assertEqual(procs, [{"pid": 5, "name": "pythonw.exe", "cmd": "pythonw tray.py"}])

    def test_find_listening_ports_uses_psutil(self):
        conns = [
            types.SimpleNamespace(laddr=types.SimpleNamespace(port=14674, ip="127.0.0.1"), status="LISTEN"),
            types.SimpleNamespace(laddr=types.SimpleNamespace(port=8777, ip="0.0.0.0"), status="LISTEN"),
            types.SimpleNamespace(laddr=types.SimpleNamespace(port=9999, ip="127.0.0.1"), status="ESTABLISHED"),
            types.SimpleNamespace(laddr=types.SimpleNamespace(port=8777, ip="::"), status="LISTEN"),
            types.SimpleNamespace(laddr=None, status="LISTEN"),
        ]
        fake_ps = types.SimpleNamespace(CONN_LISTEN="LISTEN", net_connections=lambda kind="tcp": conns)
        with mock.patch.object(platform_ops, "_psutil_module", return_value=fake_ps):
            self.assertEqual(platform_ops.find_listening_ports(), [8777, 14674])

    def test_find_listening_ports_falls_back_to_ss_without_psutil(self):
        ss_out = (
            "LISTEN 0 4096 127.0.0.1:8777 0.0.0.0:*\n"
            "LISTEN 0 128 0.0.0.0:22 0.0.0.0:*\n"
            "LISTEN 0 4096 *:14674 *:*\n"
        )
        fake_os = types.SimpleNamespace(name="posix")
        fake_shutil = types.SimpleNamespace(which=lambda name: "/usr/bin/ss" if name == "ss" else None)

        def fake_run(cmd, timeout=10):
            self.assertEqual(cmd[:2], ["/usr/bin/ss", "-ltnH"])
            return 0, ss_out, ""

        with mock.patch.object(platform_ops, "_psutil_module", return_value=None), \
                mock.patch.object(platform_ops, "os", fake_os), \
                mock.patch.object(platform_ops, "shutil", fake_shutil), \
                mock.patch.object(platform_ops, "_run_capture", side_effect=fake_run):
            self.assertEqual(platform_ops.find_listening_ports(), [22, 8777, 14674])

    def test_find_listening_ports_falls_back_when_psutil_denied(self):
        def denied(kind="tcp"):
            raise PermissionError("access denied")

        fake_ps = types.SimpleNamespace(CONN_LISTEN="LISTEN", net_connections=denied)
        fake_os = types.SimpleNamespace(name="posix")
        fake_shutil = types.SimpleNamespace(which=lambda name: "/usr/bin/ss" if name == "ss" else None)
        with mock.patch.object(platform_ops, "_psutil_module", return_value=fake_ps), \
                mock.patch.object(platform_ops, "os", fake_os), \
                mock.patch.object(platform_ops, "shutil", fake_shutil), \
                mock.patch.object(platform_ops, "_run_capture",
                                  return_value=(0, "LISTEN 0 4096 0.0.0.0:443 0.0.0.0:*\n", "")):
            self.assertEqual(platform_ops.find_listening_ports(), [443])

    def test_windows_netstat_parser(self):
        text = (
            "Active Connections\n"
            "  Proto  Local Address          Foreign Address        State           PID\n"
            "  TCP    0.0.0.0:135            0.0.0.0:0              LISTENING       4\n"
            "  TCP    127.0.0.1:14674        0.0.0.0:0              LISTENING       100\n"
            "  TCP    127.0.0.1:5000         127.0.0.1:14674        ESTABLISHED     200\n"
            "  TCP    [::]:8777              [::]:0                 LISTENING       300\n"
        )
        self.assertEqual(platform_ops._parse_windows_netstat(text), {135, 8777, 14674})


class TrayMenuTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cfg = str(Path(self._tmp.name) / "tray-config.json")
        Path(self.cfg).write_text(json.dumps({
            "appName": "silent-hub", "taskName": "silent-hub", "services": [],
        }), encoding="utf-8")
        self.status = {"services": [
            {"name": "agent-bridge", "alive": True, "port": 14674, "portOk": True, "expectedOff": False},
            {"name": "glassist", "alive": False, "port": 6054, "portOk": False, "expectedOff": False},
        ]}

    def tearDown(self):
        self._tmp.cleanup()

    def _build(self, *, on_exit=None, status=None):
        with mock.patch.object(tray.core, "build_status", return_value=status or self.status), \
                mock.patch.object(tray.core, "get_version", return_value={"label": "v2026.12.31.0000"}):
            return tray.build_menu(FAKE_PYSTRAY, self.cfg, on_exit=on_exit)

    def test_menu_lists_services_with_status_dots(self):
        menu = self._build()
        texts = [i.text for i in menu.items if isinstance(i, FakeMenuItem)]
        self.assertTrue(any(t.startswith("● agent-bridge") for t in texts))
        self.assertTrue(any(t.startswith("○ glassist") for t in texts))
        for prefix in ("🎤 음성 백엔드", "🌐 Nexus 웹 열기", "종료"):
            menu.find(prefix)
        self.assertEqual(tray.build_menu.__module__, "tray")

    def test_service_stop_uses_core_stop_service(self):
        menu = self._build()
        svc_item = menu.find("● agent-bridge")
        stop_item = next(i for i in svc_item.children if i.text == "중지")
        start_item = next(i for i in svc_item.children if i.text == "시작")
        self.assertTrue(stop_item.enabled)
        self.assertFalse(start_item.enabled)
        target = {"name": "agent-bridge", "process": "pythonw", "match": "middleware",
                  "port": 14674, "task": "", "launch": None}
        with mock.patch.object(tray.core, "find_service", return_value=target) as find, \
                mock.patch.object(tray.core, "stop_service", return_value=[123]) as stop:
            stop_item.action(None, None)
        find.assert_called_once_with(self.cfg, "agent-bridge")
        stop.assert_called_once_with(self.cfg, target)

    def test_service_start_uses_core_start_service(self):
        menu = self._build()
        svc_item = menu.find("○ glassist")
        start_item = next(i for i in svc_item.children if i.text == "시작")
        stop_item = next(i for i in svc_item.children if i.text == "중지")
        self.assertTrue(start_item.enabled)
        self.assertFalse(stop_item.enabled)
        target = {"name": "glassist", "process": "GLaSSIST", "match": "GLaSSIST.exe",
                  "port": 6054, "task": "", "launch": None}
        with mock.patch.object(tray.core, "find_service", return_value=target), \
                mock.patch.object(tray.core, "start_service", return_value="started") as start:
            start_item.action(None, None)
        start.assert_called_once_with(target)

    def test_action_failure_is_logged_not_raised(self):
        menu = self._build()
        svc_item = menu.find("○ glassist")
        start_item = next(i for i in svc_item.children if i.text == "시작")
        target = {"name": "glassist"}
        err = io.StringIO()
        with mock.patch.object(tray.core, "find_service", return_value=target), \
                mock.patch.object(tray.core, "start_service", side_effect=RuntimeError("boom")), \
                contextlib.redirect_stderr(err):
            start_item.action(mock.Mock(), None)  # 예외가 새어 나오면 안 된다
        self.assertIn("boom", err.getvalue())

    def test_voice_menu_switches_through_core(self):
        menu = self._build()
        voice_item = menu.find("🎤 음성 백엔드")
        children = voice_item.children
        self.assertEqual([c.text for c in children], ["내장 음성 (builtin)", "GLaSSIST (glassist)"])
        self.assertTrue(all(c.radio for c in children))
        with mock.patch.object(tray.core, "switch_voice_backend",
                               return_value={"backend": "glassist"}) as switch:
            children[1].action(None, None)
        switch.assert_called_once_with(self.cfg, "glassist")
        with mock.patch.object(tray.core, "get_voice_backend", return_value="glassist"):
            self.assertTrue(children[1].checked(None))
            self.assertFalse(children[0].checked(None))

    def test_tray_connects_to_core_theme_api(self):
        # d4b260ba의 테마 API(get/set, THEME_NAMES)에 tray.py가 실제로 연결된다
        getter, setter = tray.theme_api()
        self.assertTrue(callable(getter))
        self.assertTrue(callable(setter))
        self.assertEqual(set(tray.theme_names()), {"crt-green", "ega", "codec"})

    def test_theme_menu_guard_when_core_lacks_theme_api(self):
        menu = self._build()
        with mock.patch.object(tray.core, "get_tui_theme", None, create=True), \
                mock.patch.object(tray.core, "set_tui_theme", None, create=True):
            guarded = self._build()
        item = guarded.find("🎨 테마")
        self.assertIn("테마", item.text)
        self.assertFalse(item.enabled)
        self.assertIsNone(item.action)
        self.assertIsNotNone(menu)

    def test_theme_menu_uses_core_theme_helpers_when_present(self):
        getter = mock.Mock(return_value="ega")
        setter = mock.Mock(return_value="codec")
        with mock.patch.object(tray.core, "get_tui_theme", getter, create=True), \
                mock.patch.object(tray.core, "set_tui_theme", setter, create=True), \
                mock.patch.object(tray.core, "THEME_NAMES", ("crt-green", "ega", "codec"), create=True):
            menu = self._build()
            theme_item = menu.find("🎨 테마")
            children = theme_item.children
            self.assertEqual([c.text for c in children], ["crt-green", "ega", "codec"])
            self.assertTrue(all(c.radio for c in children))
            self.assertTrue(children[1].checked(None))
            self.assertFalse(children[2].checked(None))
            children[2].action(None, None)
        setter.assert_called_once_with("codec", config_path=self.cfg)

    def test_open_nexus_uses_browser(self):
        menu = self._build()
        item = menu.find("🌐 Nexus 웹 열기")
        with mock.patch.object(tray.webbrowser, "open") as opener:
            item.action(None, None)
        opener.assert_called_once_with(tray.NEXUS_URL)
        self.assertEqual(tray.NEXUS_URL, "http://127.0.0.1:8777/tui?view=nexus")

    def test_exit_calls_on_exit_or_stops_icon(self):
        exit_mock = mock.Mock()
        menu = self._build(on_exit=exit_mock)
        menu.find("종료").action(None, None)
        exit_mock.assert_called_once()
        icon = mock.Mock()
        self._build(on_exit=None).find("종료").action(icon, None)
        icon.stop.assert_called_once()

    def test_build_icon_uses_pystray_icon(self):
        created = []

        class FakeImage:
            @staticmethod
            def new(mode, size, color=None):
                return types.SimpleNamespace(mode=mode, size=size, color=color)

        class FakeDraw:
            def __init__(self, image):
                self.image = image

            def ellipse(self, box, fill=None):
                return None

        class FakeIcon:
            def __init__(self, name, image, title, menu):
                self.args = (name, image, title, menu)
                created.append(self)

        fake_draw_module = types.SimpleNamespace(Draw=FakeDraw)
        fake_pystray = types.SimpleNamespace(Menu=FakeMenu, MenuItem=FakeMenuItem, Icon=FakeIcon)
        with mock.patch.object(tray.core, "build_status", return_value=self.status), \
                mock.patch.object(tray.core, "get_version", return_value={"label": "v1"}):
            icon = tray.build_icon(fake_pystray, FakeImage, fake_draw_module, self.cfg)
        self.assertEqual(len(created), 1)
        self.assertEqual(icon.args[0], "silent-hub")
        self.assertEqual(icon.args[2], "silent-hub")
        self.assertIsInstance(icon.args[3], FakeMenu)


class TrayMissingDepsTest(unittest.TestCase):
    def test_load_pystray_raises_import_error_when_missing(self):
        with mock.patch.dict(sys.modules, {"pystray": None}):
            with self.assertRaises(ImportError):
                tray.load_pystray()

    def test_main_prints_install_hint_and_exits_nonzero(self):
        buf = io.StringIO()
        with mock.patch.object(tray, "load_pystray", side_effect=ImportError("No module named 'pystray'")):
            with contextlib.redirect_stderr(buf):
                rc = tray.main([])
        self.assertNotEqual(rc, 0)
        self.assertIn("pip install -r tools/silent-hub/requirements-hub.txt", buf.getvalue())


class ReadmeFeatureTest(unittest.TestCase):
    def setUp(self):
        self.readme = (HERE / "README.md").read_text(encoding="utf-8")
        self.web_readme = (HERE / "web" / "README.md").read_text(encoding="utf-8")

    def test_readme_covers_current_screens_and_shared_config(self):
        for needle in ("Nexus", "Services", "Storage", "tui.keybindings", "prevView", "nextView",
                       "tui.theme", "crt-green", "ega", "codec", "builtin", "glassist",
                       "[_]", "[□]", "/monitor", "/repo", "/disk", "/storage", "/용량"):
            self.assertIn(needle, self.readme, needle)

    def test_readme_covers_low_spec_rain_toggle(self):
        for needle in ("코드레인", "r", "ㄱ", "/rain", "/레인", "?rain=0", "레인"):
            self.assertIn(needle, self.readme, needle)

    def test_readme_covers_shared_structure_and_cross_platform(self):
        for needle in ("voice-state", "send_agent_chat", "ReadConsoleInputW",
                       "tray.py", "platform_ops.py", "pystray", "psutil", "launchctl",
                       "systemctl --user", "crontab", "requirements-hub.txt", "tray-status.ps1"):
            self.assertIn(needle, self.readme, needle)
        # 그리지 않던 screensaverImage/--screensaver-img(art_lines) 안내는 README에서 뺀다
        self.assertNotIn("art_lines", self.readme)
        self.assertNotIn("screensaverImage", self.readme)

    def test_readme_marks_theme_status_accurately(self):
        # d4b260ba 테마 시스템이 main에 반영된 상태를 README에 정확히 적는다
        for needle in ("d4b260ba", "/theme", "cli.py theme", "/api/theme", "core.THEMES"):
            self.assertIn(needle, self.readme, needle)
        self.assertNotIn("병렬 작업으로 진행 중", self.readme)
        self.assertNotIn("아직 반영되지 않았습니다", self.readme)

    def test_web_readme_lists_current_tabs_without_vui(self):
        for tab in ("Nexus", "Services", "Storage", "M11", "Settings"):
            self.assertIn(tab, self.web_readme)
        self.assertNotIn("Chatting", self.web_readme)
        self.assertNotIn("VUI", self.web_readme)
        self.assertNotIn("GUI Monitor", self.web_readme)
        # 구 탭 목록(VUI·Process·GUI·Chatting·Nexus) 잔재가 메인 README에 없다
        self.assertNotIn("VUI·Process", self.readme)
        self.assertNotIn("VUI·Chatting", self.readme)
        self.assertNotIn("GUI Monitor", self.readme)


if __name__ == "__main__":
    unittest.main()
