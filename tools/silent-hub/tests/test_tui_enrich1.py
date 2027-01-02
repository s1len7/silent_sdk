"""TUI 1차 보강(Agents·Tasks·Phones 알짜 정보) 회귀 테스트.

실제 Windows·adb·폰 없이 주입한 runner와 가짜 스냅샷으로 검증한다.
- Agents: 상태 조회 powershell/cmd·단순 래퍼 셸 잡음 제거와 실제 에이전트 유지,
  SessionId(S0/S1+)·실행 계정·가동 시간/CPU·리스닝 포트·고아 경고, POSIX 안전 폴백
- Tasks: 다음 실행 시각·LastTaskResult(0x0 성공 vs 실패 경고)·Principal.UserId
- Phones: 배터리 %·Android API·USB/무선 표기, adb 읽기 실패/타임아웃 폴백, 짧은 캐시
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import core_scrcpy  # noqa: E402
import core_status  # noqa: E402
import platform_ops  # noqa: E402
import tui  # noqa: E402
import tui_pages  # noqa: E402

DEVICES_JSON = """[
  {
    "serial": "adb-R3KLAAA-abcde",
    "kind": "wireless",
    "address": "192.168.0.11:37001",
    "adbTarget": "adb-R3KLAAA-abcde._adb-tls-connect._tcp",
    "connected": false,
    "scrcpyRunning": false
  },
  {
    "serial": "R5CM1234",
    "kind": "usb",
    "address": "R5CM1234",
    "adbTarget": "R5CM1234",
    "connected": true,
    "scrcpyRunning": false
  }
]"""

NOISE_PS = (
    "powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "
    "\"$kw='silent_sdk|agent-bridge|junie|cline|aside|hermes|freebuff|kilo|opencode|devin|dosbox';"
    "$all=@(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue);\""
)


def _proc(stdout="", stderr="", returncode=0):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


class FakeRunner:
    def __init__(self, result=None, error=None):
        self.calls = []
        self.result = result if result is not None else _proc()
        self.error = error

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), dict(kwargs)))
        if self.error is not None:
            raise self.error
        return self.result


class AdbDetailRunner:
    """adb -s <target> shell getprop/dumpsys 호출에 정해진 출력을 돌려준다."""

    def __init__(self, api="34\n", battery="Current Battery Service state:\n  level: 85\n  scale: 100\n",
                 error=None, returncode=0):
        self.calls = []
        self.api = api
        self.battery = battery
        self.error = error
        self.returncode = returncode

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), dict(kwargs)))
        if self.error is not None:
            raise self.error
        if self.returncode:
            return _proc(stdout="", stderr="error", returncode=self.returncode)
        if "getprop" in argv:
            return _proc(stdout=self.api)
        if "dumpsys" in argv:
            return _proc(stdout=self.battery)
        if "ip" in argv:
            return _proc(stdout="")
        return _proc(stdout="")


class AgentNoiseFilterTest(unittest.TestCase):
    def test_hub_status_query_and_simple_wrapper_shells_are_noise(self):
        noisy = [
            {"name": "powershell.exe", "cmd": NOISE_PS},
            {"name": "pwsh.exe", "cmd": "pwsh -NoProfile -Command \"Get-ScheduledTask | ConvertTo-Json\""},
            {"name": "cmd.exe", "cmd": r'cmd.exe /c "cd C:\work\silent_sdk && run.cmd"'},
            {"name": "bash", "cmd": "bash -c 'cd /srv/work/silent_sdk && ./run.sh'"},
            {"name": "C:\\Windows\\System32\\powershell.exe",
             "cmd": "powershell -Command \"$x=Get-CimInstance Win32_Process\""},
        ]
        for proc in noisy:
            with self.subTest(proc=proc):
                self.assertTrue(core_status.is_noise_process(proc))

    def test_real_agent_processes_are_kept(self):
        kept = [
            ("kilo.exe", "kilo.exe --serve C:\\work\\silent_sdk"),
            ("agy.exe", r"C:\work\bin\agy.exe run"),
            ("hermes.exe", "hermes agent --profile default"),
            ("claude.exe", "claude.exe --resume"),
            ("codex.exe", "codex.exe"),
            ("opencode.exe", "opencode.exe serve"),
            ("cline.exe", "cline.exe"),
            ("junie.exe", "junie.exe"),
            ("freebuff.exe", "freebuff.exe"),
            ("devin.exe", "devin.exe"),
            ("WindowsSandboxRemoteSession.exe", "C:\\Windows\\System32\\WindowsSandboxRemoteSession.exe"),
            ("python.exe", "python.exe C:\\work\\silent_sdk\\tools\\agent-bridge\\server.py"),
            # 셸이 실제 에이전트를 실행하는 경우는 래퍼 잡음이 아니라 유지한다.
            ("powershell.exe", "powershell.exe -Command \"claude --resume\""),
        ]
        for name, cmd in kept:
            with self.subTest(name=name):
                self.assertFalse(core_status.is_noise_process({"name": name, "cmd": cmd}))

    def test_keyword_matches_new_agents_and_keeps_agy_word_boundary(self):
        pattern = core_status._AGENT_KEYWORD_RE
        for cmd in ("claude --resume", "codex exec", "C:/bin/agy.exe run",
                    "hermes agent", "WindowsSandboxRemoteSession.exe",
                    "opencode serve", "kilo serve"):
            with self.subTest(cmd=cmd):
                self.assertTrue(pattern.search(cmd))
        self.assertIsNone(pattern.search("python3 strategy_service.py"))
        self.assertIsNone(pattern.search("python3 legacy_worker.py"))

    def test_windows_overview_filters_noise_and_keeps_agent_fields(self):
        payload = {
            "tasks": [
                {"name": "silent_sdk-backup", "state": "Ready", "last": "01-02 04:00",
                 "next": "01-03 04:00", "lastResult": 0, "principal": "SYSTEM",
                 "actions": [r"C:\work\silent_sdk\tools\backup.ps1"]},
                {"name": "OneDrive Reporting Task", "state": "Ready", "last": "01-02 04:00",
                 "next": "", "lastResult": 0, "principal": "SYSTEM",
                 "actions": [r"C:\Apps\Microsoft OneDrive\OneDrive.exe /background"]},
            ],
            "processes": [
                {"name": "powershell.exe", "pid": 1000, "mem": 40, "cmd": NOISE_PS,
                 "parent": "", "parentPid": 0, "orphan": False, "sessionId": 0,
                 "user": "SYSTEM", "cpuSeconds": 0.1, "uptimeSeconds": 1,
                 "started": "01-02 08:38", "ports": ""},
                {"name": "cmd.exe", "pid": 1001, "mem": 5,
                 "cmd": r'cmd.exe /c "C:\work\silent_sdk\run.cmd"',
                 "parent": "explorer.exe", "parentPid": 100, "orphan": False,
                 "sessionId": 1, "user": "DESKTOP\\yushan", "cpuSeconds": 0.0,
                 "uptimeSeconds": 10, "started": "01-02 08:00", "ports": ""},
                {"name": "claude.exe", "pid": 2001, "mem": 120,
                 "cmd": "claude.exe --resume", "parent": "WindowsTerminal.exe",
                 "parentPid": 100, "orphan": False, "sessionId": 1,
                 "user": "DESKTOP\\yushan", "cpuSeconds": 12.3, "uptimeSeconds": 8100,
                 "started": "01-02 06:23", "ports": "55324,8777"},
                {"name": "kilo.exe", "pid": 2002, "mem": 10,
                 "cmd": "kilo.exe serve C:\\work\\silent_sdk", "parent": "",
                 "parentPid": 99999, "orphan": True, "sessionId": 0,
                 "user": "NT AUTHORITY\\SYSTEM", "cpuSeconds": 75.2,
                 "uptimeSeconds": 90061, "started": "01-01 07:21", "ports": ""},
            ],
        }
        with mock.patch.object(core_status, "run_ps", return_value=json.dumps(payload)) as run:
            data = core_status._refresh_overview_windows()
        script = run.call_args[0][0]
        for needle in ("SessionId", "GetOwner", "Get-NetTCPConnection", "ParentProcessId",
                       "CreationDate", "UserModeTime", "NextRunTime", "LastTaskResult",
                       "Principal.UserId", "WindowsSandboxRemoteSession"):
            self.assertIn(needle, script)
        self.assertEqual([p["name"] for p in data["processes"]], ["claude.exe", "kilo.exe"])
        claude = data["processes"][0]
        self.assertEqual(claude["ports"], [55324, 8777])
        self.assertEqual(claude["sessionId"], 1)
        self.assertEqual(claude["user"], "DESKTOP\\yushan")
        self.assertEqual(claude["uptimeSeconds"], 8100)
        self.assertEqual(claude["cpuSeconds"], 12.3)
        self.assertFalse(claude["orphan"])
        self.assertEqual(claude["summary"], "claude.exe --resume")
        self.assertNotIn("cmd", claude)
        kilo = data["processes"][1]
        self.assertTrue(kilo["orphan"])
        self.assertEqual(kilo["sessionId"], 0)
        self.assertEqual([t["name"] for t in data["tasks"]], ["silent_sdk-backup"])
        task = data["tasks"][0]
        self.assertEqual(task["next"], "01-03 04:00")
        self.assertEqual(task["lastResult"], 0)
        self.assertEqual(task["principal"], "SYSTEM")


class AgentRenderTest(unittest.TestCase):
    def _status(self):
        return {
            "services": [], "ssh": {},
            "overview": {"tasks": [], "processes": [
                {"name": "claude.exe", "pid": 101, "mem": 120, "summary": "claude.exe --resume",
                 "sessionId": 1, "user": "DESKTOP\\yushan", "uptimeSeconds": 8100,
                 "cpuSeconds": 12.3, "ports": [55324], "orphan": False,
                 "parent": "WindowsTerminal.exe", "started": "01-02 06:23"},
                {"name": "kilo.exe", "pid": 202, "mem": 30, "summary": "kilo.exe serve",
                 "sessionId": 0, "user": "NT AUTHORITY\\SYSTEM", "uptimeSeconds": 90061,
                 "cpuSeconds": 75.2, "ports": [], "orphan": True,
                 "parent": "", "started": "01-01 07:21"},
            ]},
        }

    def test_agents_rows_show_session_user_uptime_cpu_ports_and_orphan_warning(self):
        frame = tui_pages.render_page_frame("agents", self._status(), width=140, height=14,
                                            color=False)
        lines = tui.ANSI_RE.sub("", frame).split("\n")
        claude = next(ln for ln in lines if "claude.exe" in ln)
        kilo = next(ln for ln in lines if "kilo.exe" in ln)
        for text in ("PID 101 · 120MB", "S1+", "yushan", "가동 2h15m", "CPU 12.3s",
                     "포트 :55324", "부모 WindowsTerminal.exe"):
            self.assertIn(text, claude)
        self.assertNotIn("! 고아", claude)
        for text in ("PID 202 · 30MB", "S0", "SYSTEM", "가동 1d1h", "CPU 1m15s", "! 고아"):
            self.assertIn(text, kilo)
        self.assertNotIn("포트", kilo)

    def test_agents_rows_stay_in_bounds_at_60_columns_with_color(self):
        frame = tui_pages.render_page_frame("agents", self._status(), width=60, height=12,
                                            color=True, selected=0)
        lines = frame.split("\n")
        self.assertEqual(len(lines), 12)
        for ln in lines:
            self.assertLessEqual(tui._disp_width(ln), 60, ln)

    def test_posix_overview_safe_fallback_drops_noise_and_has_no_win32_fields(self):
        adapter = SimpleNamespace(list_scheduled_tasks=lambda: [
            {"name": "backup.timer", "state": "Timer", "next": "Mon 04:05", "last": ""},
            {"name": "worker", "state": "Loaded", "lastExit": 0},
        ])
        procs = [
            {"pid": 10, "name": "python3", "cmd": "python3 /srv/work/silent_sdk/run.py"},
            {"pid": 11, "name": "bash", "cmd": "bash -c 'cd /srv/work/silent_sdk && ./run.sh'"},
            {"pid": 12, "name": "claude", "cmd": "claude --resume"},
        ]
        with mock.patch.object(platform_ops, "get_platform_adapter", return_value=adapter), \
                mock.patch.object(platform_ops, "iter_processes", return_value=iter(procs)):
            data = core_status._refresh_overview_posix()
        self.assertEqual([p["name"] for p in data["processes"]], ["python3", "claude"])
        for proc in data["processes"]:
            self.assertNotIn("sessionId", proc)
            self.assertNotIn("cpuSeconds", proc)
            self.assertNotIn("ports", proc)
        self.assertEqual(data["tasks"][0]["name"], "backup.timer")
        self.assertEqual(data["tasks"][0]["next"], "Mon 04:05")
        self.assertEqual(data["tasks"][1]["lastResult"], 0)
        status = {"services": [], "ssh": {}, "overview": data}
        agents = tui.ANSI_RE.sub("", tui_pages.render_page_frame(
            "agents", status, width=80, height=12, color=False))
        self.assertIn("python3", agents)
        self.assertIn("claude", agents)
        self.assertNotIn("S0", agents)
        self.assertNotIn("S1+", agents)
        self.assertNotIn("! 고아", agents)
        tasks = tui.ANSI_RE.sub("", tui_pages.render_page_frame(
            "tasks", status, width=100, height=12, color=False))
        self.assertIn("다음 Mon 04:05", tasks)
        self.assertIn("결과 0x0", tasks)


class TaskEnrichmentTest(unittest.TestCase):
    def test_repo_overview_tasks_keeps_next_last_result_and_principal(self):
        tasks = [
            {"name": "silent_sdk-backup", "state": "Ready", "last": "01-02 04:00",
             "next": "01-03 04:00", "lastResult": "0x1", "principal": "SYSTEM",
             "actions": ["C:\\work\\silent_sdk\\backup.ps1"]},
            {"name": "OneDrive Reporting Task", "state": "Ready", "last": "",
             "next": "", "lastResult": 0, "principal": "SYSTEM",
             "actions": ["C:\\Apps\\Microsoft OneDrive\\OneDrive.exe"]},
        ]
        kept = core_status._repo_overview_tasks(tasks, config_path=str(HERE / "missing.json"),
                                                roots=[])
        self.assertEqual(kept, [{
            "name": "silent_sdk-backup", "state": "Ready", "last": "01-02 04:00",
            "next": "01-03 04:00", "lastResult": 1, "principal": "SYSTEM",
        }])
        self.assertEqual(core_status.normalize_task_result("0x8004131f"), 0x8004131F)
        self.assertIsNone(core_status.normalize_task_result(""))

    def test_task_result_formatting_and_kind(self):
        self.assertEqual(tui_pages.format_task_result(0), "0x0")
        self.assertEqual(tui_pages.format_task_result(1), "0x1")
        self.assertEqual(tui_pages.format_task_result("0x41301"), "0x41301")
        self.assertEqual(tui_pages.format_task_result(None), "-")
        self.assertEqual(tui_pages.format_task_result(-15), "-15")
        self.assertEqual(tui_pages.task_result_kind(0), "ok")
        self.assertEqual(tui_pages.task_result_kind(0x41301), "neutral")
        self.assertEqual(tui_pages.task_result_kind(0x41303), "neutral")
        self.assertEqual(tui_pages.task_result_kind(1), "fail")
        self.assertEqual(tui_pages.task_result_kind(0x8004131F), "fail")
        self.assertEqual(tui_pages.task_result_kind(None), "")

    def test_tasks_rows_show_next_result_warning_and_principal(self):
        status = {"services": [], "ssh": {}, "overview": {"tasks": [
            {"name": "silent-hub", "state": "Running", "last": "01-02 08:00",
             "next": "01-02 09:00", "lastResult": 0, "principal": "DESKTOP\\yushan"},
            {"name": "silent_sdk-backup", "state": "Ready", "last": "01-02 04:00",
             "next": "", "lastResult": 1, "principal": "SYSTEM"},
            {"name": "silent_sdk-never", "state": "Ready", "last": "",
             "next": "", "lastResult": None, "principal": ""},
            {"name": "backup.timer", "state": "Timer", "next": "Mon 04:05"},
        ], "processes": []}}
        frame = tui_pages.render_page_frame("tasks", status, width=140, height=16, color=False)
        lines = tui.ANSI_RE.sub("", frame).split("\n")
        ok_row = next(ln for ln in lines if "silent-hub" in ln)
        fail_row = next(ln for ln in lines if "silent_sdk-backup" in ln)
        none_row = next(ln for ln in lines if "silent_sdk-never" in ln)
        timer_row = next(ln for ln in lines if "backup.timer" in ln)
        self.assertIn("다음 01-02 09:00", ok_row)
        self.assertIn("결과 0x0", ok_row)
        self.assertNotIn("! 결과", ok_row)
        self.assertIn("계정 DESKTOP\\yushan", ok_row)
        self.assertIn("다음 -", fail_row)
        self.assertIn("! 결과 0x1", fail_row)
        self.assertIn("계정 SYSTEM", fail_row)
        self.assertIn("결과 -", none_row)
        self.assertIn("계정 -", none_row)
        self.assertIn("다음 Mon 04:05", timer_row)
        self.assertNotIn("결과", timer_row)
        self.assertNotIn("계정", timer_row)

    def test_tasks_enter_detail_includes_new_fields(self):
        status = {"services": [], "ssh": {}, "overview": {"tasks": [
            {"name": "silent-hub", "state": "Running", "next": "01-02 09:00",
             "lastResult": 0, "principal": "SYSTEM"},
        ], "processes": []}}
        sel, action = tui_pages.handle_page_key("tasks", "enter", 0, status)
        self.assertEqual(sel, 0)
        self.assertEqual(action[0], "detail")
        self.assertIn("다음 01-02 09:00", action[1])
        self.assertIn("결과 0x0", action[1])
        self.assertIn("계정 SYSTEM", action[1])


class PhoneEnrichmentTest(unittest.TestCase):
    def setUp(self):
        core._reset_cache()
        self.addCleanup(core._reset_cache)
        self.tmp = Path(tempfile.mkdtemp(prefix="scrcpy-detail-test-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, True))

    def test_parse_battery_and_api_levels(self):
        sample = ("Current Battery Service state:\n"
                  "  AC powered: false\n  USB powered: true\n"
                  "  status: 2\n  level: 85\n  scale: 100\n")
        self.assertEqual(core.parse_battery_level(sample), 85)
        self.assertEqual(core.parse_battery_level("74\n"), 74)
        self.assertEqual(core.parse_battery_level("Battery Level: 61%"), 61)
        for bad in ("", "level: 150", "error: device offline", None):
            with self.subTest(bad=bad):
                self.assertIsNone(core.parse_battery_level(bad))
        self.assertEqual(core.parse_api_level("34\n"), 34)
        self.assertEqual(core.parse_api_level("ro.build.version.sdk=33\n"), 33)
        for bad in ("", "error: device offline", "9999", None):
            with self.subTest(bad=bad):
                self.assertIsNone(core.parse_api_level(bad))

    def test_read_device_details_uses_adb_shell_and_short_timeout(self):
        target = "adb-R3KLAAA-abcde._adb-tls-connect._tcp"
        runner = AdbDetailRunner()
        details = core.read_device_details(target, runner=runner, adb="/tools/adb",
                                           timeout=core.DETAIL_TIMEOUT_SECONDS)
        self.assertEqual(details, {"api": 34, "battery": 85, "tailscaleIp": None})
        self.assertEqual(len(runner.calls), 3)
        self.assertEqual(runner.calls[0][0],
                         ["/tools/adb", "-s", target, "shell", "getprop",
                          "ro.build.version.sdk"])
        self.assertEqual(runner.calls[1][0],
                         ["/tools/adb", "-s", target, "shell", "dumpsys", "battery"])
        self.assertEqual(runner.calls[2][0],
                         ["/tools/adb", "-s", target, "shell", "ip", "-4", "addr", "show"])
        for _argv, kwargs in runner.calls:
            self.assertIs(kwargs["shell"], False)
            self.assertEqual(kwargs["timeout"], core.DETAIL_TIMEOUT_SECONDS)
        self.assertLessEqual(core.DETAIL_TIMEOUT_SECONDS, 3.0)
        self.assertGreaterEqual(core.DETAIL_CACHE_SECONDS, 10.0)

    def test_read_device_details_falls_back_on_failure_timeout_and_missing_adb(self):
        target = "R5CM1234"
        timed = AdbDetailRunner(error=subprocess.TimeoutExpired("adb", 2.5))
        self.assertEqual(core.read_device_details(target, runner=timed, adb="/tools/adb"),
                         {"api": None, "battery": None, "tailscaleIp": None})
        bad = AdbDetailRunner(returncode=1)
        self.assertEqual(core.read_device_details(target, runner=bad, adb="/tools/adb"),
                         {"api": None, "battery": None, "tailscaleIp": None})
        runner = AdbDetailRunner()
        self.assertEqual(core.read_device_details("bad;rm", runner=runner, adb="/tools/adb"),
                         {"api": None, "battery": None, "tailscaleIp": None})
        self.assertEqual(runner.calls, [])
        self.assertEqual(core.read_device_details(target, runner=runner,
                                                  which=lambda name: None),
                         {"api": None, "battery": None, "tailscaleIp": None})
        self.assertEqual(runner.calls, [])

    def test_device_details_cache_and_reset(self):
        runner = AdbDetailRunner()
        first = core.device_details("R5CM1234", runner=runner, adb="/tools/adb")
        self.assertEqual(first, {"api": 34, "battery": 85, "tailscaleIp": None})
        self.assertEqual(len(runner.calls), 3)
        second = core.device_details("R5CM1234", runner=runner, adb="/tools/adb")
        self.assertEqual(second, first)
        self.assertEqual(len(runner.calls), 3)  # 캐시 적중
        core._reset_cache()
        core.device_details("R5CM1234", runner=runner, adb="/tools/adb")
        self.assertEqual(len(runner.calls), 6)

    def test_enrich_devices_skips_unconnected_and_sets_fallback_fields(self):
        runner = AdbDetailRunner()
        result = {"ok": True, "error": "", "devices": core.parse_device_list(DEVICES_JSON)}
        enriched = core.enrich_devices(result, runner=runner, adb="/tools/adb")
        wireless, usb = enriched["devices"]
        self.assertIsNone(wireless["api"])
        self.assertIsNone(wireless["battery"])
        self.assertEqual(usb["api"], 34)
        self.assertEqual(usb["battery"], 85)
        self.assertEqual([c[0][2] for c in runner.calls], ["R5CM1234", "R5CM1234", "R5CM1234"])

    def test_cached_list_force_enriches_connected_devices(self):
        list_runner = FakeRunner(_proc(stdout=DEVICES_JSON))
        detail_runner = AdbDetailRunner()
        res = core.cached_list(force=True, runner=list_runner, detail_runner=detail_runner,
                               platform="posix", base_dir=self.tmp,
                               which=lambda name: "/tools/adb" if name == "adb" else None)
        self.assertEqual(len(list_runner.calls), 1)
        self.assertEqual(len(detail_runner.calls), 3)
        wireless, usb = res["devices"]
        self.assertIsNone(wireless["battery"])
        self.assertEqual(usb["battery"], 85)
        self.assertEqual(usb["api"], 34)

    def test_cached_list_skips_adb_when_only_list_runner_is_injected(self):
        res = core.cached_list(force=True, runner=FakeRunner(_proc(stdout=DEVICES_JSON)),
                               platform="posix", base_dir=self.tmp,
                               which=lambda name: None)
        self.assertNotIn("battery", res["devices"][1])

    def test_phone_rows_show_battery_api_kind_and_dash_fallback(self):
        status = {"scrcpy": {"error": "", "loading": False, "devices": [
            {"serial": "adb-W1", "kind": "wireless", "address": "192.168.0.11:37001",
             "connected": True, "scrcpyRunning": True, "battery": 72, "api": 34},
            {"serial": "U1", "kind": "usb", "address": "U1",
             "connected": True, "scrcpyRunning": False, "battery": None, "api": None},
        ]}}
        frame = tui_pages.render_page_frame("scrcpy", status, width=120, height=14, color=False)
        lines = tui.ANSI_RE.sub("", frame).split("\n")
        wireless = next(ln for ln in lines if "adb-W1" in ln)
        usb = next(ln for ln in lines if "[USB] U1" in ln)
        self.assertIn("[무선]", wireless)
        self.assertIn("배터리 72%", wireless)
        self.assertIn("API 34", wireless)
        self.assertIn("[USB]", usb)
        self.assertIn("배터리 -", usb)
        self.assertIn("API -", usb)
        narrow = tui_pages.render_page_frame("scrcpy", status, width=60, height=12, color=True)
        for ln in narrow.split("\n"):
            self.assertLessEqual(tui._disp_width(ln), 60, ln)


if __name__ == "__main__":
    unittest.main()
