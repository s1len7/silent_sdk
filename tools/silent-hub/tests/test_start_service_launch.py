"""감독형(launch) 모듈 start_service 실기동·검증 회귀 테스트 (이슈 #212).

core_service.start_service()가 launch 모듈(agent-bridge, wakeword@control-chat-ui 등)을
정지 표시만 지우고 "started"라고 속이지 않고, tray-status.ps1 Invoke-ModuleEnsure과
같은 방식으로 직접 띄운 뒤 실제 생존(포트·match 프로세스)을 확인하는지 검증한다.
실패(실행 오류·즉시 종료·포트 미응답·확인 시간 초과·트레이 미실행)는 RuntimeError로
이유가 드러나야 하고, 이미 살아 있으면 중복 실행 없이 already-running을 돌려줘야 한다.
"""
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
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import core_service  # noqa: E402

CONFIG_PATH = HERE / "tray-config.json"


class FakeProc:
    def __init__(self, pid=4321, exit_code=None):
        self.pid = pid
        self.exit_code = exit_code
        self.poll_calls = 0

    def poll(self):
        self.poll_calls += 1
        return self.exit_code


class FakeRunner:
    """subprocess.Popen 대역. 호출마다 명령·인자를 기록한다."""

    def __init__(self, proc=None, error=None, on_call=None):
        self.proc = proc or FakeProc()
        self.error = error
        self.on_call = on_call
        self.calls = []

    def __call__(self, command, **kwargs):
        self.calls.append((command, kwargs))
        if self.on_call:
            self.on_call()
        if self.error:
            raise self.error
        return self.proc


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds if seconds > 0 else 0.001


def fake_os(name="nt"):
    return types.SimpleNamespace(name=name, environ=os.environ)


def agent_bridge_svc(**overrides):
    svc = {
        "name": "agent-bridge",
        "process": "pythonw",
        "match": "middleware.py",
        "port": 14674,
        "task": "",
        "unit": "",
        "dependsOn": "",
        "launch": {
            "file": "pythonw",
            "args": "agent-bridge\\middleware.py --config agent-bridge\\config.json",
        },
    }
    svc.update(overrides)
    return svc


def wakeword_svc(**overrides):
    svc = {
        "name": "wakeword@control-chat-ui",
        "process": "python",
        "match": "wakeword.py",
        "port": 0,
        "task": "",
        "unit": "",
        "dependsOn": "",
        "launch": {
            "file": "powershell",
            "args": "-NoProfile -ExecutionPolicy Bypass -Command "
                    "uv run control-chat-ui/wakeword.py --profile muse",
        },
    }
    svc.update(overrides)
    return svc


class LaunchStartTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmp_dir = Path(self.tmp.name)
        tmp_patch = mock.patch.object(core, "_runtime_tmp_dir", return_value=self.tmp_dir)
        tmp_patch.start()
        self.addCleanup(tmp_patch.stop)
        clock = FakeClock()
        time_patch = mock.patch.object(
            core_service, "time", types.SimpleNamespace(
                monotonic=clock.monotonic, sleep=clock.sleep))
        time_patch.start()
        self.addCleanup(time_patch.stop)

    def _start(self, svc, runner, **kwargs):
        patch_os = mock.patch.object(core_service, "os", fake_os("nt"))
        patch_os.start()
        self.addCleanup(patch_os.stop)
        return core_service.start_service(svc, popen=runner, **kwargs)


class LaunchStartSuccessTest(LaunchStartTestBase):
    def test_agent_bridge_stopped_flag_removed_and_process_verified(self):
        svc = agent_bridge_svc()
        flag = core_service._stopped_flag(svc)
        flag.write_text("stopped", encoding="utf-8")
        state = {"up": False}
        procs = [{"pid": 991, "name": "pythonw.exe",
                  "cmd": "pythonw.exe agent-bridge\\middleware.py --config agent-bridge\\config.json"}]
        runner = FakeRunner(proc=FakeProc(pid=991), on_call=lambda: state.update(up=True))

        def list_procs(names):
            return procs if state["up"] else []

        with mock.patch.object(core, "port_ok", side_effect=lambda port: state["up"]), \
                mock.patch.object(core, "list_processes", side_effect=list_procs), \
                mock.patch.object(core_service, "_resolve_pythonw",
                                  return_value=r"C:\Python311\pythonw.exe"):
            res = self._start(svc, runner, verify_timeout=0.5, poll_interval=0.0)

        self.assertEqual(res, "started")
        self.assertFalse(flag.exists())
        self.assertEqual(len(runner.calls), 1)
        command, kwargs = runner.calls[0]
        self.assertEqual(
            command,
            r"C:\Python311\pythonw.exe agent-bridge\middleware.py --config agent-bridge\config.json")
        self.assertEqual(kwargs["cwd"], str(core.HERE))
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertEqual(kwargs["creationflags"], 0x08000000)

    def test_wakeword_powershell_module_started_and_matched(self):
        svc = wakeword_svc()
        state = {"up": False}
        procs = [{"pid": 555, "name": "python.exe",
                  "cmd": "python control-chat-ui/wakeword.py --profile muse"}]
        runner = FakeRunner(proc=FakeProc(pid=222), on_call=lambda: state.update(up=True))

        with mock.patch.object(core, "port_ok") as port_ok, \
                mock.patch.object(core, "list_processes",
                                  side_effect=lambda names: procs if state["up"] else []):
            res = self._start(svc, runner, verify_timeout=0.5, poll_interval=0.0)

        self.assertEqual(res, "started")
        port_ok.assert_not_called()
        command, kwargs = runner.calls[0]
        self.assertEqual(
            command,
            "conhost.exe --headless powershell.exe -NoProfile -ExecutionPolicy Bypass "
            "-Command uv run control-chat-ui/wakeword.py --profile muse")
        self.assertEqual(kwargs["creationflags"], 0x08000000)

    def test_port_only_success_reports_started(self):
        svc = agent_bridge_svc()
        state = {"up": False}
        runner = FakeRunner(proc=FakeProc(pid=300), on_call=lambda: state.update(up=True))
        with mock.patch.object(core, "port_ok", side_effect=lambda port: state["up"]), \
                mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core_service, "_resolve_pythonw",
                                  return_value=r"C:\Python311\pythonw.exe"):
            res = self._start(svc, runner, verify_timeout=0.5, poll_interval=0.0)
        self.assertEqual(res, "started")

    def test_launch_without_health_probe_checks_wrapper_process(self):
        exe = "C:" + "\\Program Files\\custom.exe"
        svc = {"name": "custom", "process": "", "match": "", "port": 0, "task": "",
               "launch": {"file": exe, "args": "--serve"}}
        runner = FakeRunner(proc=FakeProc(pid=77, exit_code=None))
        res = self._start(svc, runner, verify_timeout=0.0, poll_interval=0.0)
        self.assertEqual(res, "started")
        self.assertEqual(runner.calls[0][0], '"%s" --serve' % exe)


class LaunchStartFailureTest(LaunchStartTestBase):
    def test_spawn_error_surfaces_reason_with_missing_tray_hint(self):
        svc = agent_bridge_svc()
        flag = core_service._stopped_flag(svc)
        flag.write_text("stopped", encoding="utf-8")
        runner = FakeRunner(error=OSError("Access is denied"))
        with mock.patch.object(core_service, "_resolve_pythonw",
                               return_value=r"C:\Python311\pythonw.exe"), \
                mock.patch.object(core, "port_ok", return_value=False), \
                mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core_service, "_tray_running", return_value=False):
            with self.assertRaises(RuntimeError) as ctx:
                self._start(svc, runner, verify_timeout=0.0, poll_interval=0.0)
        msg = str(ctx.exception)
        self.assertIn("agent-bridge: launch failed: Access is denied", msg)
        self.assertIn("tray supervisor is not running", msg)
        self.assertNotEqual(msg, "started")
        self.assertEqual(len(runner.calls), 1)
        self.assertFalse(flag.exists())

    def test_missing_tray_supervisor_detection(self):
        tray_proc = [{"pid": 12, "name": "powershell.exe",
                      "cmd": "powershell.exe -File C:\\repo\\tools\\silent-hub\\platform-windows\\tray-status.ps1"}]
        with mock.patch.object(core_service, "os", fake_os("nt")), \
                mock.patch.object(core, "list_processes", return_value=tray_proc):
            self.assertTrue(core_service._tray_running())
        with mock.patch.object(core_service, "os", fake_os("nt")), \
                mock.patch.object(core, "list_processes", return_value=[{"pid": 5, "name": "powershell.exe", "cmd": "powershell -Command dir"}]):
            self.assertFalse(core_service._tray_running())
        with mock.patch.object(core_service, "os", fake_os("nt")), \
                mock.patch.object(core, "list_processes", side_effect=OSError("query failed")):
            self.assertFalse(core_service._tray_running())
        with mock.patch.object(core_service, "os", fake_os("posix")):
            self.assertFalse(core_service._tray_running())

    def test_immediate_exit_surfaces_exit_code_and_running_tray_hint(self):
        svc = agent_bridge_svc()
        runner = FakeRunner(proc=FakeProc(pid=77, exit_code=3))
        with mock.patch.object(core_service, "_resolve_pythonw",
                               return_value=r"C:\Python311\pythonw.exe"), \
                mock.patch.object(core, "port_ok", return_value=False), \
                mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core_service, "_tray_running", return_value=True):
            with self.assertRaises(RuntimeError) as ctx:
                self._start(svc, runner, verify_timeout=0.3, poll_interval=0.05)
        msg = str(ctx.exception)
        self.assertIn("exit code 3", msg)
        self.assertIn("port 14674", msg)
        self.assertIn("tray supervisor is running and will retry", msg)

    def test_zero_exit_before_service_ready_is_reported(self):
        svc = wakeword_svc()
        runner = FakeRunner(proc=FakeProc(pid=78, exit_code=0))
        with mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core_service, "_tray_running", return_value=False):
            with self.assertRaises(RuntimeError) as ctx:
                self._start(svc, runner, verify_timeout=0.3, poll_interval=0.05)
        msg = str(ctx.exception)
        self.assertIn("exited (exit code 0)", msg)
        self.assertIn("process matching 'wakeword.py'", msg)

    def test_port_not_responding_surfaces_health_failure(self):
        svc = agent_bridge_svc()
        state = {"up": False}
        procs = [{"pid": 991, "name": "pythonw.exe", "cmd": "pythonw middleware.py"}]
        runner = FakeRunner(proc=FakeProc(pid=991), on_call=lambda: state.update(up=True))
        with mock.patch.object(core, "port_ok", return_value=False), \
                mock.patch.object(core, "list_processes",
                                  side_effect=lambda names: procs if state["up"] else []), \
                mock.patch.object(core_service, "_resolve_pythonw",
                                  return_value=r"C:\Python311\pythonw.exe"), \
                mock.patch.object(core_service, "_tray_running", return_value=False):
            with self.assertRaises(RuntimeError) as ctx:
                self._start(svc, runner, verify_timeout=0.3, poll_interval=0.05)
        msg = str(ctx.exception)
        self.assertIn("process started (pid 991)", msg)
        self.assertIn("port 14674 did not respond", msg)

    def test_still_running_but_unverified_surfaces_timeout(self):
        svc = wakeword_svc()
        runner = FakeRunner(proc=FakeProc(pid=222, exit_code=None))
        with mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core_service, "_tray_running", return_value=False):
            with self.assertRaises(RuntimeError) as ctx:
                self._start(svc, runner, verify_timeout=0.3, poll_interval=0.05)
        msg = str(ctx.exception)
        self.assertIn("launch process is running (pid 222)", msg)
        self.assertIn("was not observed", msg)

    def test_launch_missing_file_and_missing_pythonw_surface_clear_errors(self):
        svc = {"name": "broken", "process": "", "match": "", "port": 0, "task": "",
               "launch": {"file": "", "args": "--x"}}
        runner = FakeRunner()
        with mock.patch.object(core, "port_ok", return_value=False):
            with self.assertRaises(RuntimeError) as ctx:
                self._start(svc, runner, verify_timeout=0.0, poll_interval=0.0)
        self.assertIn("launch command is not configured", str(ctx.exception))
        self.assertEqual(runner.calls, [])

        svc2 = agent_bridge_svc()
        with mock.patch.object(core_service, "_resolve_pythonw", return_value=""), \
                mock.patch.object(core, "port_ok", return_value=False), \
                mock.patch.object(core, "list_processes", return_value=[]):
            with self.assertRaises(RuntimeError) as ctx:
                self._start(svc2, runner, verify_timeout=0.0, poll_interval=0.0)
        self.assertIn("pythonw.exe not found", str(ctx.exception))
        self.assertEqual(runner.calls, [])

    def test_non_windows_without_runner_is_rejected(self):
        svc = wakeword_svc()
        with mock.patch.object(core_service, "os", fake_os("posix")), \
                mock.patch.object(core, "port_ok", return_value=False), \
                mock.patch.object(core, "list_processes", return_value=[]):
            with self.assertRaises(RuntimeError) as ctx:
                core_service.start_service(svc, verify_timeout=0.0, poll_interval=0.0)
        self.assertIn("Windows tray supervisor", str(ctx.exception))
        self.assertIn("unsupported on posix", str(ctx.exception))


class LaunchStartIdempotencyTest(LaunchStartTestBase):
    def test_repeated_start_when_alive_returns_already_running_no_spawn(self):
        svc = wakeword_svc()
        flag = core_service._stopped_flag(svc)
        flag.write_text("stopped", encoding="utf-8")
        procs = [{"pid": 555, "name": "python.exe", "cmd": "python control-chat-ui/wakeword.py"}]
        runner = FakeRunner()
        with mock.patch.object(core, "list_processes", return_value=procs):
            first = self._start(svc, runner, verify_timeout=0.0, poll_interval=0.0)
            flag.write_text("stopped", encoding="utf-8")
            second = self._start(svc, runner, verify_timeout=0.0, poll_interval=0.0)
        self.assertEqual(first, "already-running")
        self.assertEqual(second, "already-running")
        self.assertEqual(runner.calls, [])
        self.assertFalse(flag.exists())

    def test_port_up_returns_already_running_without_spawn(self):
        svc = agent_bridge_svc()
        runner = FakeRunner()
        with mock.patch.object(core, "port_ok", return_value=True), \
                mock.patch.object(core, "list_processes") as list_procs:
            res = self._start(svc, runner, verify_timeout=0.0, poll_interval=0.0)
        self.assertEqual(res, "already-running")
        self.assertEqual(runner.calls, [])
        list_procs.assert_not_called()

    def test_second_start_after_successful_spawn_does_not_double_spawn(self):
        svc = wakeword_svc()
        state = {"up": False}
        procs = [{"pid": 555, "name": "python.exe", "cmd": "python control-chat-ui/wakeword.py"}]
        runner = FakeRunner(proc=FakeProc(pid=222), on_call=lambda: state.update(up=True))
        with mock.patch.object(core, "list_processes",
                               side_effect=lambda names: procs if state["up"] else []):
            first = self._start(svc, runner, verify_timeout=0.5, poll_interval=0.0)
            second = self._start(svc, runner, verify_timeout=0.5, poll_interval=0.0)
        self.assertEqual(first, "started")
        self.assertEqual(second, "already-running")
        self.assertEqual(len(runner.calls), 1)

    def test_already_running_but_port_down_raises_without_spawn(self):
        svc = agent_bridge_svc()
        runner = FakeRunner()
        procs = [{"pid": 991, "name": "pythonw.exe", "cmd": "pythonw middleware.py"}]
        with mock.patch.object(core, "port_ok", return_value=False), \
                mock.patch.object(core, "list_processes", return_value=procs):
            with self.assertRaises(RuntimeError) as ctx:
                self._start(svc, runner, verify_timeout=0.0, poll_interval=0.0)
        msg = str(ctx.exception)
        self.assertIn("already running (pid 991)", msg)
        self.assertIn("port 14674 is not responding", msg)
        self.assertEqual(runner.calls, [])


class LaunchCommandShapesTest(unittest.TestCase):
    def test_all_repo_launch_services_build_commands(self):
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        launch_svcs = [s for s in cfg["services"] if s.get("launch")]
        names = {s["name"] for s in launch_svcs}
        self.assertIn("agent-bridge", names)
        self.assertIn("wakeword@control-chat-ui", names)
        with mock.patch.object(core_service, "_resolve_pythonw",
                               return_value=r"C:\Py\pythonw.exe"):
            for raw in launch_svcs:
                with self.subTest(service=raw["name"]):
                    command = core_service._launch_command(raw)
                    self.assertTrue(command)
                    launch = raw["launch"]
                    if launch["file"] == "powershell":
                        self.assertTrue(command.startswith("conhost.exe --headless powershell.exe "))
                    elif launch["file"] == "cmd":
                        self.assertTrue(command.startswith("conhost.exe --headless cmd.exe "))

    def test_repo_command_examples(self):
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        by_name = {s["name"]: s for s in cfg["services"]}
        with mock.patch.object(core_service, "_resolve_pythonw",
                               return_value=r"C:\Py\pythonw.exe"):
            self.assertEqual(
                core_service._launch_command(by_name["agent-bridge"]),
                r"C:\Py\pythonw.exe agent-bridge\middleware.py --config agent-bridge\config.json")
            self.assertEqual(
                core_service._launch_command(by_name["wakeword@control-chat-ui"]),
                "conhost.exe --headless powershell.exe -NoProfile -ExecutionPolicy Bypass "
                "-Command uv run control-chat-ui/wakeword.py --profile muse")
            self.assertEqual(
                core_service._launch_command(by_name["Freebuff Bridge"]),
                "conhost.exe --headless cmd.exe /c agent-bridge\\freebuff-bridge.cmd")
            glassist = core_service._launch_command(by_name["glassist"])
            self.assertIn("'GLaSSIST\\GLaSSIST.exe')\"", glassist)

    def test_pythonw_resolution_prefers_virtual_env(self):
        with tempfile.TemporaryDirectory() as td:
            venv = Path(td) / "venv"
            scripts = venv / "Scripts"
            scripts.mkdir(parents=True)
            exe = scripts / "pythonw.exe"
            exe.write_bytes(b"")
            with mock.patch.dict(os.environ, {"VIRTUAL_ENV": str(venv)}):
                self.assertEqual(core_service._resolve_pythonw(), str(exe))


if __name__ == "__main__":
    unittest.main()
