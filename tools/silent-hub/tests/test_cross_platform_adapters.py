"""Cross-platform adapter regression tests (platform_ops, window_probe, caption_posix).

Covers mocked Windows/macOS/Linux subprocess outputs, graceful missing-tool and
missing-permission fallbacks, POSIX caption overlay/Web widget/tray restart
helpers, control-chat-ui non-Windows fallback, docs coverage, and zero shell=True.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
CONTROL_DIR = HERE / "control-chat-ui"
for _path in (str(HERE), str(CONTROL_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import core  # noqa: E402
import core_service  # noqa: E402
import core_status  # noqa: E402
import core_voice  # noqa: E402
import platform_ops  # noqa: E402
import window_probe  # noqa: E402

CAPTION_SPEC = importlib.util.spec_from_file_location(
    "caption_posix", CONTROL_DIR / "caption_posix.py")
CAPTION_POSIX = importlib.util.module_from_spec(CAPTION_SPEC)
assert CAPTION_SPEC and CAPTION_SPEC.loader
CAPTION_SPEC.loader.exec_module(CAPTION_POSIX)

SERVER_SPEC = importlib.util.spec_from_file_location(
    "cross_platform_control_chat_ui_server", CONTROL_DIR / "server.py")
CHAT_SERVER = importlib.util.module_from_spec(SERVER_SPEC)
assert SERVER_SPEC and SERVER_SPEC.loader
SERVER_SPEC.loader.exec_module(CHAT_SERVER)


class PlatformKeyTest(unittest.TestCase):
    def test_explicit_platform_names(self):
        self.assertEqual(platform_ops.platform_key("nt"), "windows")
        self.assertEqual(platform_ops.platform_key("darwin"), "macos")
        self.assertEqual(platform_ops.platform_key("posix"), "linux")
        self.assertEqual(platform_ops.platform_key("linux"), "linux")
        self.assertEqual(platform_ops.platform_key("plan9"), "unsupported")

    def test_default_uses_sys_platform_for_macos_os_name_posix(self):
        fake_os = types.SimpleNamespace(name="posix", path=os.path, getuid=os.getuid)
        with mock.patch.object(platform_ops, "os", fake_os), \
                mock.patch.object(platform_ops.sys, "platform", "darwin"):
            self.assertEqual(platform_ops.platform_key(), "macos")
            self.assertIsInstance(platform_ops.get_platform_adapter(), platform_ops.MacOSAdapter)
        with mock.patch.object(platform_ops, "os", fake_os), \
                mock.patch.object(platform_ops.sys, "platform", "linux"):
            self.assertEqual(platform_ops.platform_key(), "linux")
            self.assertIsInstance(platform_ops.get_platform_adapter(), platform_ops.LinuxAdapter)
        with mock.patch.object(platform_ops, "os", types.SimpleNamespace(name="nt")), \
                mock.patch.object(platform_ops.sys, "platform", "win32"):
            self.assertEqual(platform_ops.platform_key(), "windows")
            self.assertIsInstance(platform_ops.get_platform_adapter(), platform_ops.WindowsAdapter)

    def test_unsupported_platform_raises_clear_error(self):
        with mock.patch.object(platform_ops, "os", types.SimpleNamespace(name="posix")), \
                mock.patch.object(platform_ops.sys, "platform", "plan9"):
            with self.assertRaises(platform_ops.PlatformUnsupportedError) as ctx:
                platform_ops.get_platform_adapter()
        self.assertIn("not available", str(ctx.exception))

    def test_core_reexports_new_helpers(self):
        for name in ("platform_key", "PlatformUnsupportedError", "resolve_powershell",
                     "run_powershell", "terminate_process", "open_web_widget", "restart_tray"):
            self.assertTrue(hasattr(core, name), name)


class PowerShelFallbackTest(unittest.TestCase):
    def test_posix_without_pwsh_raises_clear_message(self):
        with mock.patch.object(platform_ops.os, "name", "posix"), \
                mock.patch.object(platform_ops.shutil, "which", return_value=None), \
                mock.patch.object(platform_ops.subprocess, "run") as run:
            self.assertIsNone(platform_ops.resolve_powershell())
            with self.assertRaises(platform_ops.PlatformUnsupportedError) as ctx:
                platform_ops.run_powershell("Get-Date")
        run.assert_not_called()
        self.assertIn("pwsh", str(ctx.exception))

    def test_posix_pwsh_runs_without_shell_or_console_flags(self):
        res = types.SimpleNamespace(returncode=0, stdout=" ok \n", stderr="")
        with mock.patch.object(platform_ops.os, "name", "posix"), \
                mock.patch.object(platform_ops.shutil, "which",
                                  side_effect=lambda name: "/usr/local/bin/pwsh" if name == "pwsh" else None), \
                mock.patch.object(platform_ops.subprocess, "run", return_value=res) as run:
            out = platform_ops.run_powershell("Write-Output ok")
        self.assertEqual(out, "ok")
        argv = run.call_args[0][0]
        self.assertEqual(argv[:5], ["/usr/local/bin/pwsh", "-NoProfile", "-ExecutionPolicy",
                                    "Bypass", "-Command"])
        self.assertNotIn("shell", run.call_args[1])
        self.assertNotIn("creationflags", run.call_args[1])

    def test_posix_pwsh_failure_raises_runtime_error(self):
        res = types.SimpleNamespace(returncode=1, stdout="", stderr="boom")
        with mock.patch.object(platform_ops.os, "name", "posix"), \
                mock.patch.object(platform_ops.shutil, "which",
                                  side_effect=lambda name: "pwsh" if name == "pwsh" else None), \
                mock.patch.object(platform_ops.subprocess, "run", return_value=res):
            with self.assertRaises(RuntimeError):
                platform_ops.run_powershell("exit 1")

    def test_windows_uses_powershell_exe_and_console_flag(self):
        res = types.SimpleNamespace(returncode=0, stdout="ok", stderr="")
        with mock.patch.object(platform_ops.os, "name", "nt"), \
                mock.patch.object(platform_ops.shutil, "which",
                                  side_effect=lambda name: "powershell.exe" if name == "powershell.exe" else None), \
                mock.patch.object(platform_ops.subprocess, "run", return_value=res) as run:
            platform_ops.run_powershell("Write-Output ok")
        self.assertEqual(run.call_args[0][0][0], "powershell.exe")
        self.assertEqual(run.call_args[1]["creationflags"], 0x08000000)


class ProcessAndTaskFallbackTest(unittest.TestCase):
    def test_list_processes_posix_filters_by_name_and_exe_alias(self):
        procs = [
            {"pid": 1, "name": "python3", "cmd": "python3 tray.py"},
            {"pid": 2, "name": "node", "cmd": "node server.js"},
            {"pid": 3, "name": "python.exe", "cmd": "pythonw tray.py"},
        ]
        with mock.patch.object(platform_ops, "iter_processes", side_effect=lambda: iter(procs)):
            self.assertEqual([p["pid"] for p in core_status._list_processes_posix(["python3"])], [1])
            self.assertEqual([p["pid"] for p in core_status._list_processes_posix(["python"])], [3])

    def test_list_processes_posix_failure_is_empty(self):
        with mock.patch.object(platform_ops, "iter_processes", side_effect=OSError("ps missing")):
            self.assertEqual(core_status._list_processes_posix(["python"]), [])

    def test_adapter_task_states_maps_loaded_to_ready(self):
        fake_adapter = types.SimpleNamespace(list_scheduled_tasks=lambda: [
            {"name": "com.example.agent", "state": "Loaded"},
            {"name": "com.example.run", "state": "Running"},
        ])
        with mock.patch.object(platform_ops, "get_platform_adapter", return_value=fake_adapter):
            states = core_status._adapter_task_states(["com.example.agent", "com.example.run", "missing"])
        self.assertEqual(states["com.example.agent"], "Ready")
        self.assertEqual(states["com.example.run"], "Running")
        self.assertEqual(states["missing"], "Missing")

    def test_task_states_non_windows_uses_units_then_adapter(self):
        services = [{"unit": "agent.service", "task": ""}]
        with mock.patch.object(core_status.os, "name", "posix"), \
                mock.patch.object(core_status, "_systemd_unit_states",
                                  return_value={"agent.service": "Running"}) as units:
            self.assertEqual(core_status.task_states(services), {"agent.service": "Running"})
        units.assert_called_once_with(["agent.service"])
        services = [{"unit": "", "task": "com.example.agent"}]
        with mock.patch.object(core_status.os, "name", "posix"), \
                mock.patch.object(core_status, "_adapter_task_states",
                                  return_value={"com.example.agent": "Ready"}) as adapter:
            self.assertEqual(core_status.task_states(services), {"com.example.agent": "Ready"})
        adapter.assert_called_once_with(["com.example.agent"])

    def test_refresh_overview_posix_shape(self):
        fake_adapter = types.SimpleNamespace(list_scheduled_tasks=lambda: [
            {"name": "agent.service", "state": "Running", "next": "tomorrow"},
        ])
        procs = [
            {"pid": 10, "name": "python3", "cmd": "python3 /repo/silent_sdk/tools/silent-hub/tray.py"},
            {"pid": 11, "name": "bash", "cmd": "bash unrelated"},
        ]
        with mock.patch.object(platform_ops, "get_platform_adapter", return_value=fake_adapter), \
                mock.patch.object(platform_ops, "iter_processes", return_value=iter(procs)):
            data = core_status._refresh_overview_posix()
        self.assertEqual(data["tasks"], [{"name": "agent.service", "state": "Running",
                                         "last": "tomorrow", "next": "tomorrow"}])
        self.assertEqual(len(data["processes"]), 1)
        self.assertEqual(data["processes"][0]["pid"], 10)
        self.assertIn("summary", data["processes"][0])

    def test_run_ps_non_windows_delegates_to_platform_ops(self):
        with mock.patch.object(core_status.os, "name", "posix"), \
                mock.patch.object(platform_ops, "run_powershell", return_value="ok") as run:
            self.assertEqual(core_status.run_ps("Write-Output ok"), "ok")
        run.assert_called_once_with("Write-Output ok", timeout=20)


class ServiceDispatchTest(unittest.TestCase):
    def test_start_stop_task_uses_platform_adapter_on_posix(self):
        fake_adapter = mock.Mock()
        fake_adapter.start_task.return_value = "started"
        fake_adapter.stop_task.return_value = "stopped"
        fake_os = types.SimpleNamespace(name="posix", getpid=os.getpid)
        svc = {"name": "demo", "task": "demo.service", "process": "demo",
               "match": "demo", "launch": None}
        with mock.patch.object(core_service, "os", fake_os), \
                mock.patch.object(core, "get_platform_adapter", return_value=fake_adapter):
            self.assertEqual(core_service.start_service(svc), "started")
            fake_adapter.start_task.assert_called_once_with("demo.service")
        with mock.patch.object(core_service, "os", fake_os), \
                mock.patch.object(core, "get_platform_adapter", return_value=fake_adapter), \
                mock.patch.object(core, "load_config", return_value=[svc]), \
                mock.patch.object(core, "list_processes", return_value=[
                    {"pid": 55, "name": "demo", "cmd": "demo --serve"}]), \
                mock.patch.object(core, "find_matches", return_value=[
                    {"pid": 55, "name": "demo", "cmd": "demo --serve"}]), \
                mock.patch.object(core, "terminate_process", return_value=True) as term:
            pids = core_service.stop_service("/tmp/cfg.json", svc)
        self.assertEqual(pids, [55])
        fake_adapter.stop_task.assert_called_once_with("demo.service")
        term.assert_called_once_with(55)

    def test_terminate_process_posix_signals_and_ignores_self(self):
        with mock.patch.object(platform_ops.os, "name", "posix"), \
                mock.patch.object(platform_ops.os, "getpid", return_value=100), \
                mock.patch.object(platform_ops.os, "kill") as kill:
            self.assertTrue(platform_ops.terminate_process(200))
            self.assertFalse(platform_ops.terminate_process(100))
            self.assertFalse(platform_ops.terminate_process(0))
        self.assertTrue(kill.called)

    def test_terminate_process_posix_missing_pid_returns_false(self):
        with mock.patch.object(platform_ops.os, "name", "posix"), \
                mock.patch.object(platform_ops.os, "getpid", return_value=100), \
                mock.patch.object(platform_ops.os, "kill", side_effect=ProcessLookupError()):
            self.assertFalse(platform_ops.terminate_process(999))


class WindowProbeParsingTest(unittest.TestCase):
    def test_platform_backend_values(self):
        for plat, expected in (("win32", "windows"), ("darwin", "macos"),
                               ("linux2", "linux"), ("freebsd14", "unsupported")):
            with mock.patch.object(window_probe.sys, "platform", plat):
                self.assertEqual(window_probe.platform_backend(), expected)

    def test_windows_json_list_and_single_object(self):
        payload = json.dumps([
            {"id": "1234", "title": "Muse", "app": "Muse.Root", "pid": 9},
            {"id": "1235", "title": "  ", "app": "empty", "pid": 10},
        ])
        windows = window_probe.parse_windows_json(payload)
        self.assertEqual(windows, [{"id": "1234", "title": "Muse", "app": "Muse.Root",
                                    "pid": 9, "backend": "windows"}])
        single = window_probe.parse_windows_json(json.dumps(
            {"id": "42", "title": "Pickle", "app": "PickleWindows", "pid": 7}))
        self.assertEqual(len(single), 1)
        self.assertEqual(single[0]["title"], "Pickle")

    def test_windows_backend_uses_powershell_output(self):
        payload = json.dumps([{"id": "1", "title": "Muse", "app": "Muse", "pid": 3}])
        with mock.patch.object(window_probe, "platform_backend", return_value="windows"), \
                mock.patch.object(window_probe.shutil, "which", return_value="powershell.exe"), \
                mock.patch.object(window_probe, "_run", return_value=(0, payload, "")) as run:
            windows = window_probe.list_windows()
        self.assertEqual(windows[0]["title"], "Muse")
        self.assertEqual(run.call_args[0][0][0], "powershell.exe")

    def test_windows_missing_powershell_and_failure_return_empty(self):
        with mock.patch.object(window_probe, "platform_backend", return_value="windows"), \
                mock.patch.object(window_probe.shutil, "which", return_value=None), \
                mock.patch.object(window_probe, "_run") as run:
            self.assertEqual(window_probe.list_windows(), [])
        run.assert_not_called()
        with mock.patch.object(window_probe, "platform_backend", return_value="windows"), \
                mock.patch.object(window_probe.shutil, "which", return_value="powershell.exe"), \
                mock.patch.object(window_probe, "_run", return_value=(1, "", "denied")):
            self.assertEqual(window_probe.list_windows(), [])

    def test_macos_apple_script_output_parsing(self):
        out = "101\tMuse\tMuse - Chat\n102\tSafari\tYouTube\n\nmalformed\n"
        windows = window_probe.parse_macos_output(out)
        self.assertEqual([w["title"] for w in windows], ["Muse - Chat", "YouTube"])
        self.assertEqual(windows[0]["pid"], 101)
        self.assertEqual(windows[0]["app"], "Muse")
        self.assertEqual(windows[0]["backend"], "macos")

    def test_macos_permission_denied_returns_empty(self):
        denied = (1, "", "execution error: System Events got an error: osascript is not allowed assistive access. (-1743)")
        with mock.patch.object(window_probe, "platform_backend", return_value="macos"), \
                mock.patch.object(window_probe.shutil, "which", return_value="/usr/bin/osascript"), \
                mock.patch.object(window_probe, "_run", return_value=denied):
            self.assertEqual(window_probe.list_windows(), [])

    def test_macos_missing_osascript_returns_empty(self):
        with mock.patch.object(window_probe, "platform_backend", return_value="macos"), \
                mock.patch.object(window_probe.shutil, "which", return_value=None), \
                mock.patch.object(window_probe, "_run") as run:
            self.assertEqual(window_probe.list_windows(), [])
        run.assert_not_called()

    def test_linux_wmctrl_parses_lp_and_l_formats(self):
        out = (
            "0x03a00003  0 1234 host Muse - Chat\n"
            "0x03a00004  0 host YouTube Widget\n"
            "garbage line\n"
        )
        windows = window_probe.parse_wmctrl_output(out)
        self.assertEqual(len(windows), 2)
        self.assertEqual(windows[0]["id"], "0x03a00003")
        self.assertEqual(windows[0]["pid"], 1234)
        self.assertEqual(windows[0]["title"], "Muse - Chat")
        self.assertIsNone(windows[1]["pid"])
        self.assertEqual(windows[1]["title"], "YouTube Widget")

    def test_linux_wmctrl_backend_calls_wmctrl_without_shell(self):
        out = "0x01 0 321 host Pickle\n"
        with mock.patch.object(window_probe, "platform_backend", return_value="linux"), \
                mock.patch.object(window_probe.shutil, "which",
                                  side_effect=lambda name: "/usr/bin/wmctrl" if name == "wmctrl" else None), \
                mock.patch.object(window_probe, "_run", return_value=(0, out, "")) as run:
            windows = window_probe.list_windows()
        self.assertEqual(windows[0]["title"], "Pickle")
        self.assertEqual(run.call_args[0][0][:2], ["/usr/bin/wmctrl", "-lp"])

    def test_linux_xdotool_fallback(self):
        def fake_run(argv, timeout=8):
            if argv[1] == "search":
                return 0, "100 200\n", ""
            if argv[1] == "getwindowname":
                return 0, ("Muse\n" if argv[2] == "100" else "Safari\n"), ""
            if argv[1] == "getwindowpid":
                return 0, "77\n", ""
            return 1, "", ""

        with mock.patch.object(window_probe, "platform_backend", return_value="linux"), \
                mock.patch.object(window_probe.shutil, "which",
                                  side_effect=lambda name: "/usr/bin/xdotool" if name == "xdotool" else None), \
                mock.patch.object(window_probe, "_run", side_effect=fake_run):
            windows = window_probe.list_windows()
        self.assertEqual([w["title"] for w in windows], ["Muse", "Safari"])
        self.assertEqual(windows[0]["pid"], 77)

    def test_linux_headless_without_tools_or_atspi_returns_empty(self):
        with mock.patch.object(window_probe, "platform_backend", return_value="linux"), \
                mock.patch.object(window_probe.shutil, "which", return_value=None), \
                mock.patch.dict(sys.modules, {"pyatspi": None}):
            self.assertEqual(window_probe.list_windows(), [])

    def test_linux_atspi_fallback(self):
        class FakeChild:
            name = "KakaoTalk"

            def getRole(self):
                return fake_pyatspi.ROLE_FRAME

            def get_process_id(self):
                return 88

        class FakeApp:
            name = "KakaoTalk"

            def __iter__(self):
                return iter([FakeChild()])

        fake_pyatspi = types.SimpleNamespace(
            ROLE_FRAME=1, ROLE_DIALOG=2, ROLE_WINDOW=3,
            Registry=types.SimpleNamespace(
                getDesktop=lambda i: [FakeApp()]),
        )
        with mock.patch.object(window_probe, "platform_backend", return_value="linux"), \
                mock.patch.object(window_probe.shutil, "which", return_value=None), \
                mock.patch.dict(sys.modules, {"pyatspi": fake_pyatspi}):
            windows = window_probe.list_windows()
        self.assertEqual(windows, [{"id": "88", "title": "KakaoTalk", "app": "KakaoTalk",
                                    "pid": 88, "backend": "linux"}])

    def test_find_window_by_caption_regex_and_fallback(self):
        windows = [
            {"id": "1", "title": "Muse - Chat", "app": "Muse", "pid": 1, "backend": "linux"},
            {"id": "2", "title": "YouTube", "app": "chrome", "pid": 2, "backend": "linux"},
        ]
        self.assertEqual(window_probe.find_window_by_caption(r"^muse\b", windows)["id"], "1")
        self.assertEqual(window_probe.find_window_by_caption("YouTube", windows)["id"], "2")
        # 잘못된 정규식은 문자열 그대로 찾는다
        self.assertEqual(window_probe.find_window_by_caption("[bad", windows), None)
        self.assertIsNone(window_probe.find_window_by_caption("", windows))
        self.assertIsNone(window_probe.find_window_by_caption("Nope", windows))


class OpenWebWidgetTest(unittest.TestCase):
    def test_posix_focuses_existing_window(self):
        found = {"id": "0x01", "title": "YouTube", "app": "chrome", "pid": 5, "backend": "linux"}
        calls = []

        def fake_runner(argv):
            calls.append(argv)
            return 0, "", ""

        with mock.patch.object(platform_ops, "platform_key", return_value="linux"), \
                mock.patch.object(platform_ops.shutil, "which",
                                  side_effect=lambda name: "/usr/bin/wmctrl" if name == "wmctrl" else None):
            result = platform_ops.open_web_widget(
                "https://youtube.com", title_pattern="YouTube",
                finder=lambda pattern: found, runner=fake_runner)
        self.assertTrue(result["ok"])
        self.assertEqual(result["opened"], "focused")
        self.assertTrue(result["focused"])
        self.assertEqual(calls[0], ["/usr/bin/wmctrl", "-ia", "0x01"])

    def test_posix_opens_chrome_app_window_when_not_found(self):
        captured = {}

        def fake_popen(argv, **kwargs):
            captured["argv"] = argv
            captured["kwargs"] = kwargs
            return types.SimpleNamespace(pid=4242)

        with mock.patch.object(platform_ops, "platform_key", return_value="linux"), \
                mock.patch.object(platform_ops.shutil, "which",
                                  side_effect=lambda name: "/usr/bin/google-chrome" if name == "google-chrome" else None):
            result = platform_ops.open_web_widget(
                "https://example.org/ha", title_pattern="Home Assistant",
                finder=lambda pattern: None, popen=fake_popen)
        self.assertTrue(result["ok"])
        self.assertEqual(result["opened"], "app-window")
        self.assertEqual(result["pid"], 4242)
        self.assertEqual(captured["argv"], [
            "/usr/bin/google-chrome", "--app=https://example.org/ha", "--window-size=390,844"])
        self.assertTrue(captured["kwargs"]["start_new_session"])
        self.assertNotIn("shell", captured["kwargs"])

    def test_posix_falls_back_to_default_browser_when_no_chrome(self):
        opened = []
        with mock.patch.object(platform_ops, "platform_key", return_value="macos"), \
                mock.patch.object(platform_ops.shutil, "which", return_value=None):
            result = platform_ops.open_web_widget(
                "https://example.org", title_pattern="HA",
                finder=lambda pattern: None, opener=lambda url: opened.append(url) or True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["opened"], "browser")
        self.assertEqual(opened, ["https://example.org"])

    def test_posix_browser_open_failure_is_reported_not_raised(self):
        def boom(url):
            raise RuntimeError("no display")

        with mock.patch.object(platform_ops, "platform_key", return_value="linux"), \
                mock.patch.object(platform_ops.shutil, "which", return_value=None):
            result = platform_ops.open_web_widget("https://example.org", finder=lambda p: None,
                                                  opener=boom)
        self.assertFalse(result["ok"])
        self.assertIn("no display", result["message"])

    def test_empty_url_rejected(self):
        self.assertFalse(platform_ops.open_web_widget("")["ok"])

    def test_windows_delegates_to_existing_powershell_script(self):
        calls = []

        def fake_runner(cmd, **kwargs):
            calls.append((cmd, kwargs))
            return types.SimpleNamespace(returncode=0, stdout="widget: opened", stderr="")

        with tempfile.TemporaryDirectory() as td:
            script = Path(td) / "platform-windows" / "open-web-widget.ps1"
            script.parent.mkdir(parents=True)
            script.write_text("# stub", encoding="utf-8")
            fake_win_os = types.SimpleNamespace(name="nt", path=os.path)
            with mock.patch.object(platform_ops, "platform_key", return_value="windows"), \
                    mock.patch.object(platform_ops, "os", fake_win_os), \
                    mock.patch.object(platform_ops, "resolve_powershell", return_value="powershell.exe"):
                result = platform_ops.open_web_widget(
                    "https://youtube.com", title_pattern="YouTube", match_tab=True,
                    base_dir=td, runner=fake_runner)
        self.assertTrue(result["ok"])
        cmd = calls[0][0]
        self.assertEqual(cmd[:6], ["powershell.exe", "-NoProfile", "-ExecutionPolicy",
                                   "Bypass", "-File", str(script)])
        self.assertIn("-Url", cmd)
        self.assertIn("-MatchTab", cmd)
        self.assertEqual(cmd[cmd.index("-Width") + 1], "390")
        self.assertEqual(cmd[cmd.index("-Height") + 1], "844")
        self.assertEqual(platform_ops.WIDGET_WINDOW_SIZE, "390,844")
        self.assertIn("creationflags", calls[0][1])

    def test_windows_missing_script_returns_clear_error(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(platform_ops, "platform_key", return_value="windows"):
            result = platform_ops.open_web_widget("https://youtube.com", base_dir=td)
        self.assertFalse(result["ok"])
        self.assertIn("open-web-widget.ps1", result["message"])


class RestartTrayTest(unittest.TestCase):
    def test_posix_restarts_running_tray_py(self):
        spawned = {}

        def fake_popen(argv, **kwargs):
            spawned["argv"] = argv
            spawned["kwargs"] = kwargs
            return types.SimpleNamespace(pid=9001)

        with tempfile.TemporaryDirectory() as td:
            tray_script = Path(td) / "tray.py"
            tray_script.write_text("# stub", encoding="utf-8")
            with mock.patch.object(platform_ops.os, "name", "posix"), \
                    mock.patch.object(platform_ops, "terminate_process", return_value=True) as term:
                result = platform_ops.restart_tray(
                    config_path=str(Path(td) / "tray-config.json"), base_dir=td,
                    processes=[
                        {"pid": 300, "name": "python3", "cmd": "python3 /x/tray.py"},
                        {"pid": 301, "name": "bash", "cmd": "bash unrelated"},
                    ],
                    popen=fake_popen)
        self.assertTrue(result["ok"])
        self.assertTrue(result["restarted"])
        self.assertEqual(result["pids"], [300])
        term.assert_called_once_with(300)
        self.assertEqual(spawned["argv"], [
            sys.executable, str(tray_script), "--config", str(Path(td) / "tray-config.json")])
        self.assertTrue(spawned["kwargs"]["start_new_session"])

    def test_posix_no_running_tray_reports_not_restarted(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "tray.py").write_text("# stub", encoding="utf-8")
            with mock.patch.object(platform_ops.os, "name", "posix"), \
                    mock.patch.object(platform_ops, "terminate_process") as term, \
                    mock.patch.object(platform_ops.subprocess, "Popen") as popen:
                result = platform_ops.restart_tray(base_dir=td, processes=[])
        self.assertFalse(result["ok"])
        self.assertIn("no running tray.py", result["message"])
        term.assert_not_called()
        popen.assert_not_called()

    def test_posix_missing_tray_script_reports_clear_error(self):
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(platform_ops.os, "name", "posix"):
            result = platform_ops.restart_tray(base_dir=td, processes=[])
        self.assertFalse(result["ok"])
        self.assertIn("tray.py not found", result["message"])

    def test_windows_delegates_to_restart_hub_ps1(self):
        calls = []

        def fake_runner(cmd, **kwargs):
            calls.append((cmd, kwargs))
            return types.SimpleNamespace(returncode=0, stdout="restarted", stderr="")

        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "restart-hub.ps1").write_text("# stub", encoding="utf-8")
            with mock.patch.object(platform_ops.os, "name", "nt"), \
                    mock.patch.object(platform_ops, "resolve_powershell", return_value="powershell.exe"):
                result = platform_ops.restart_tray(base_dir=td, runner=fake_runner)
        self.assertTrue(result["ok"])
        self.assertEqual(calls[0][0][:6], ["powershell.exe", "-NoProfile", "-ExecutionPolicy",
                                          "Bypass", "-File", str(Path(td) / "restart-hub.ps1")])
        self.assertEqual(calls[0][1]["creationflags"], 0x08000000)


class CaptionPosixTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tray = self.root / "tools" / "silent-hub"
        (self.tray / "control-chat-ui").mkdir(parents=True)
        self.script = self.tray / "control-chat-ui" / "caption_posix.py"
        self.script.write_text("# stub", encoding="utf-8")
        self.pid_path = self.root / "tmp" / "voice-caption.pid"
        self.state_path = self.root / "tmp" / "voice-caption.json"

    def test_repo_has_posix_caption_script_and_path_helper(self):
        repo_script = core_voice._posix_caption_script_path(str(HERE))
        self.assertEqual(repo_script, CONTROL_DIR / "caption_posix.py")
        self.assertTrue(repo_script.is_file())
        self.assertEqual(core_voice.CAPTION_POSIX_SCRIPT_NAME, "caption_posix.py")
        # Windows 경로는 그대로 caption.ps1이다
        self.assertEqual(core_voice._caption_script_path(str(HERE)), CONTROL_DIR / "caption.ps1")

    def test_posix_spawn_launches_caption_posix_and_records_pid(self):
        proc = mock.Mock(pid=4321)
        with mock.patch.object(core_voice, "_is_windows", return_value=False), \
                mock.patch.object(core_voice.subprocess, "Popen", return_value=proc) as popen:
            result = core.spawn_caption_window(base_dir=self.tray)
        self.assertIs(result, proc)
        args, kwargs = popen.call_args
        self.assertEqual(args[0], [sys.executable, str(self.script),
                                   "--state-path", str(self.state_path),
                                   "--parent-pid", str(os.getpid())])
        self.assertTrue(kwargs["start_new_session"])
        self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertNotIn("creationflags", kwargs)
        self.assertEqual(self.pid_path.read_text(encoding="utf-8").strip(), "4321")

    def test_posix_spawn_without_script_returns_none(self):
        (self.script).unlink()
        with mock.patch.object(core_voice, "_is_windows", return_value=False), \
                mock.patch.object(core_voice.subprocess, "Popen") as popen:
            self.assertIsNone(core.spawn_caption_window(base_dir=self.tray))
        popen.assert_not_called()

    def test_posix_stop_signals_only_caption_posix_process(self):
        self.pid_path.parent.mkdir(parents=True, exist_ok=True)
        self.pid_path.write_text("777\n", encoding="utf-8")
        procs = [{"pid": 777, "name": "python3", "cmd": "python3 caption_posix.py --state-path x"}]
        with mock.patch.object(core_voice, "_is_windows", return_value=False), \
                mock.patch.object(platform_ops, "iter_processes", return_value=iter(procs)), \
                mock.patch.object(core_voice.os, "kill") as kill:
            core.stop_caption_window(base_dir=self.tray)
        kill.assert_called_once()
        self.assertFalse(self.pid_path.exists())

    def test_posix_stop_ignores_unrelated_pid(self):
        self.pid_path.parent.mkdir(parents=True, exist_ok=True)
        self.pid_path.write_text("777\n", encoding="utf-8")
        procs = [{"pid": 777, "name": "bash", "cmd": "bash unrelated"}]
        with mock.patch.object(core_voice, "_is_windows", return_value=False), \
                mock.patch.object(platform_ops, "iter_processes", return_value=iter(procs)), \
                mock.patch.object(core_voice.os, "kill") as kill:
            core.stop_caption_window(base_dir=self.tray)
        kill.assert_not_called()
        self.assertFalse(self.pid_path.exists())

    def test_caption_posix_load_state_contract(self):
        now = 1000.0
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(
            {"label": "뮤즈 녹음 중", "tone": "recording", "expires_at": now + 5}),
            encoding="utf-8")
        with mock.patch.object(CAPTION_POSIX.time, "time", return_value=now):
            state = CAPTION_POSIX.load_state(str(self.state_path))
        self.assertEqual(state["label"], "뮤즈 녹음 중")
        self.assertEqual(state["tone"], "recording")
        self.assertAlmostEqual(state["remaining"], 5.0)
        with mock.patch.object(CAPTION_POSIX.time, "time", return_value=now + 10):
            self.assertIsNone(CAPTION_POSIX.load_state(str(self.state_path)))
        self.state_path.write_text("{corrupt", encoding="utf-8")
        self.assertIsNone(CAPTION_POSIX.load_state(str(self.state_path)))
        self.assertIsNone(CAPTION_POSIX.load_state(str(self.state_path) + ".missing"))

    def test_caption_posix_script_reads_shared_fields(self):
        src = (CONTROL_DIR / "caption_posix.py").read_text(encoding="utf-8")
        for needle in ("label", "tone", "expires_at", "recording", "--state-path", "topmost"):
            self.assertIn(needle, src)


class ChatServerNonWindowsFallbackTest(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "non-Windows fallback path")
    def test_status_uses_caption_probe_without_uia_worker(self):
        muse = CHAT_SERVER.load_profile("muse")
        found = {"id": "0x01", "title": "Muse", "app": "Muse", "pid": 10, "backend": "linux"}
        with mock.patch.object(CHAT_SERVER.window_probe, "platform_backend", return_value="linux"), \
                mock.patch.object(CHAT_SERVER.window_probe, "find_window_by_caption", return_value=found) as find, \
                mock.patch.object(CHAT_SERVER.subprocess, "run") as subproc_run:
            result = CHAT_SERVER.run_worker("status", "muse")
        self.assertTrue(result["ok"])
        self.assertEqual(result["platform"], "linux")
        self.assertTrue(result["window_found"])
        self.assertEqual(result["window_title"], "Muse")
        self.assertFalse(result["send_supported"])
        self.assertTrue(find.called)
        subproc_run.assert_not_called()
        self.assertEqual(muse["name"], "muse")

    @unittest.skipIf(os.name == "nt", "non-Windows fallback path")
    def test_status_window_missing_reports_error_code(self):
        with mock.patch.object(CHAT_SERVER.window_probe, "platform_backend", return_value="macos"), \
                mock.patch.object(CHAT_SERVER.window_probe, "find_window_by_caption", return_value=None):
            result = CHAT_SERVER.run_worker("status", "muse")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error_code"], "window_missing")

    @unittest.skipIf(os.name == "nt", "non-Windows fallback path")
    def test_uia_actions_return_clear_platform_unsupported(self):
        with mock.patch.object(CHAT_SERVER.window_probe, "platform_backend", return_value="linux"):
            result = CHAT_SERVER.run_worker_with_retry("read", "muse", count=5)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error_code"], "platform_unsupported")
        self.assertIn("Windows", result["error"])


class ReadmeAndStaticGuardsTest(unittest.TestCase):
    def test_readmes_document_adapters_and_unverified_gui_status(self):
        hub_readme = (HERE / "README.md").read_text(encoding="utf-8")
        ui_readme = (CONTROL_DIR / "README.md").read_text(encoding="utf-8")
        tests_readme = (HERE / "tests" / "README.md").read_text(encoding="utf-8")
        for needle in ("window_probe.py", "caption_posix.py", "platform_ops.py",
                       "실기 미검증", "wmctrl", "xdotool", "osascript", "pwsh"):
            self.assertIn(needle, hub_readme, needle)
        for needle in ("window_probe.py", "caption_posix.py", "list_windows",
                       "find_window_by_caption", "platform_backend", "실기 미검증"):
            self.assertIn(needle, ui_readme, needle)
        self.assertIn("test_cross_platform_adapters.py", tests_readme)

    def test_no_shell_true_in_changed_modules(self):
        files = [
            HERE / "platform_ops.py",
            HERE / "core_status.py",
            HERE / "core_service.py",
            HERE / "core_voice.py",
            HERE / "core.py",
            HERE / "monitor-server.py",
            CONTROL_DIR / "window_probe.py",
            CONTROL_DIR / "caption_posix.py",
            CONTROL_DIR / "server.py",
            HERE / "platform-windows" / "launch_widget.py",
        ]
        for path in files:
            src = path.read_text(encoding="utf-8")
            self.assertNotIn("shell=True", src, path)
            self.assertNotIn("shell = True", src, path)

    def test_window_probe_uses_explicit_shell_false(self):
        src = (CONTROL_DIR / "window_probe.py").read_text(encoding="utf-8")
        self.assertIn('"shell": False', src)
        self.assertIn("subprocess.run(argv, **kwargs)", src)

    def test_platform_ops_never_imports_windll_at_module_level(self):
        src = (HERE / "platform_ops.py").read_text(encoding="utf-8")
        self.assertNotIn("ctypes.windll", src)
        self.assertIn("class PlatformUnsupportedError", src)


if __name__ == "__main__":
    unittest.main()
