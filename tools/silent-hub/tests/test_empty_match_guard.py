"""빈 match 전체 프로세스 매칭·살상 차단 회귀 테스트.

tray-config.json의 OpenUltron·windows-mcp처럼 process·match가 모두 빈 서비스는
`needle in cmd`(빈 문자열)가 명령줄이 있는 모든 프로세스에 참이라, find_matches()가
감시 대상이 아닌 프로세스까지 일치로 잡고 stop_service()가 그 pid를 종료할 수 있었다.
빈 match는 프로세스 매칭을 하지 않고, stop_service()도 pid를 계산·종료하지 않으며,
포트 같은 다른 생존 신호가 있는 서비스만 설정으로 허용되는지 검증한다.
"""
import json
import os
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
import core_status  # noqa: E402

CONFIG_PATH = HERE / "tray-config.json"
TRAY_PS1 = HERE / "platform-windows" / "tray-status.ps1"

# 감시 대상이 아닌, 명령줄이 있는 임의 프로세스들. 빈 match라면 모두 일치했다.
FOREIGN_PROCS = [
    {"pid": 101, "name": "ssh", "cmd": "ssh -L 8770:localhost:8770 user@host"},
    {"pid": 102, "name": "powershell", "cmd": "powershell -File remote-mcp\\run.ps1 -Supervise"},
    {"pid": 103, "name": "python", "cmd": "python remote-mcp\\server.py"},
    {"pid": 104, "name": "node", "cmd": "node server.ts"},
    {"pid": 105, "name": "bash", "cmd": "bash unrelated"},
]


def load_repo_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))


def repo_service(name):
    return next(s for s in load_repo_config()["services"] if s["name"] == name)


class FindMatchesEmptyMatchGuardTest(unittest.TestCase):
    def test_repo_empty_match_services_match_nothing(self):
        for name in ("OpenUltron", "windows-mcp"):
            with self.subTest(service=name):
                svc = repo_service(name)
                self.assertEqual(svc["process"], "")
                self.assertEqual(svc["match"], "")
                self.assertEqual(core_status.find_matches(svc, FOREIGN_PROCS), [])

    def test_empty_match_never_matches_even_with_process_name(self):
        for match in ("", "   ", "\t"):
            svc = {"name": "svc", "process": "python", "match": match}
            with self.subTest(match=match):
                self.assertEqual(core_status.find_matches(svc, FOREIGN_PROCS), [])

    def test_missing_match_key_matches_nothing(self):
        self.assertEqual(core_status.find_matches({"name": "svc", "process": ""}, FOREIGN_PROCS), [])
        self.assertEqual(core_status.find_matches({"name": "svc", "process": "python"}, FOREIGN_PROCS), [])

    def test_non_empty_match_still_matches(self):
        svc = {"name": "bridge", "process": "python", "match": "remote-mcp"}
        self.assertEqual([m["pid"] for m in core_status.find_matches(svc, FOREIGN_PROCS)], [103])


class BuildStatusPortOnlyLivenessTest(unittest.TestCase):
    def _config_file(self, services):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "tray-config.json"
        path.write_text(json.dumps({"appName": "silent-hub", "services": services}),
                        encoding="utf-8")
        return str(path)

    def _build(self, config_path, port_result):
        with mock.patch.object(core, "list_processes", return_value=list(FOREIGN_PROCS)), \
                mock.patch.object(core_status, "task_states", return_value={}), \
                mock.patch.object(core_status, "port_ok", return_value=port_result), \
                mock.patch.object(core_status, "overview", return_value={}), \
                mock.patch.object(core, "get_version", return_value="0"):
            return core_status.build_status(config_path, force=True, include_overview=False)

    def test_port_only_services_never_report_foreign_pids(self):
        services = [
            {"name": "OpenUltron", "process": "", "match": "", "port": 8000},
            {"name": "windows-mcp", "process": "", "match": "", "port": 14676},
        ]
        path = self._config_file(services)
        dead = {s["name"]: s for s in self._build(path, False)["services"]}
        for name in ("OpenUltron", "windows-mcp"):
            self.assertFalse(dead[name]["alive"], name)
            self.assertEqual(dead[name]["pids"], [], name)
        alive = {s["name"]: s for s in self._build(path, True)["services"]}
        for name in ("OpenUltron", "windows-mcp"):
            self.assertTrue(alive[name]["alive"], name)
            self.assertEqual(alive[name]["pids"], [], name)

    def test_windows_tray_and_python_core_liveness_rules_agree(self):
        # 트레이 Test-ModuleRunning은 빈 match를 "실행 중"과 매칭하지 않고 그대로
        # return $true로 빠지며, Get-ServiceInfo는 process가 비면 ".exe" 이름으로
        # 거르므로 프로세스 일치는 하나도 없다. 그래서 빈 match 서비스의 생존 판정은
        # 포트 응답뿐이다 — core.build_status와 같은 규칙이어야 한다.
        ps1 = TRAY_PS1.read_text(encoding="utf-8-sig")
        module_body = ps1[ps1.index("function Test-ModuleRunning"):ps1.index("function Invoke-ModuleEnsure")]
        self.assertIn("if (-not $match) { return $true }", module_body)
        self.assertIn('$allProcNames["$($s.Process).exe"] = $true', ps1)
        for svc in load_repo_config()["services"]:
            if str(svc.get("match") or "").strip():
                continue
            with self.subTest(service=svc["name"]):
                # 빈 match 서비스는 포트가 있어야 트레이·코어 모두 생존 신호를 갖는다.
                self.assertGreater(int(svc.get("port") or 0), 0)
                self.assertEqual(core_status.find_matches(svc, FOREIGN_PROCS), [])
                # 빈 process면 Windows 트레이 Get-ServiceInfo의 procNames는
                # @(".exe")뿐이라 어떤 프로세스 이름과도 일치하지 않는다.
                self.assertEqual(svc.get("process", ""), "")
                self.assertEqual(["%s.exe" % svc.get("process", "")], [".exe"])


class StopServiceEmptyMatchGuardTest(unittest.TestCase):
    def _svc(self, **overrides):
        svc = {"name": "OpenUltron", "process": "", "match": "", "port": 8000,
               "task": "", "unit": "", "launch": None}
        svc.update(overrides)
        return svc

    def test_empty_match_posix_skips_pid_kill_even_if_find_matches_lies(self):
        fake_os = types.SimpleNamespace(name="posix", getpid=os.getpid)
        fake_adapter = mock.Mock()
        svc = self._svc()
        with mock.patch.object(core_service, "os", fake_os), \
                mock.patch.object(core, "get_platform_adapter", return_value=fake_adapter), \
                mock.patch.object(core, "load_config", return_value=[svc]) as load, \
                mock.patch.object(core, "list_processes", return_value=list(FOREIGN_PROCS)) as procs, \
                mock.patch.object(core, "find_matches",
                                  return_value=[{"pid": 103, "name": "python", "cmd": "x"}]) as find, \
                mock.patch.object(core, "terminate_process") as term:
            pids = core_service.stop_service("/tmp/cfg.json", svc)
        self.assertEqual(pids, [])
        load.assert_not_called()
        procs.assert_not_called()
        find.assert_not_called()
        term.assert_not_called()
        fake_adapter.stop_task.assert_not_called()

    def test_empty_match_with_task_stops_only_the_task(self):
        fake_os = types.SimpleNamespace(name="posix", getpid=os.getpid)
        fake_adapter = mock.Mock()
        svc = self._svc(name="OpenUltron task", match="", process="", task="OpenUltron")
        with mock.patch.object(core_service, "os", fake_os), \
                mock.patch.object(core, "get_platform_adapter", return_value=fake_adapter), \
                mock.patch.object(core, "load_config", return_value=[svc]), \
                mock.patch.object(core, "terminate_process") as term:
            pids = core_service.stop_service("/tmp/cfg.json", svc)
        self.assertEqual(pids, [])
        fake_adapter.stop_task.assert_called_once_with("OpenUltron")
        term.assert_not_called()

    def test_whitespace_match_is_treated_as_empty(self):
        fake_os = types.SimpleNamespace(name="posix", getpid=os.getpid)
        svc = self._svc(match="   ", process="python")
        with mock.patch.object(core_service, "os", fake_os), \
                mock.patch.object(core, "load_config", return_value=[svc]) as load, \
                mock.patch.object(core, "terminate_process") as term:
            self.assertEqual(core_service.stop_service("/tmp/cfg.json", svc), [])
        load.assert_not_called()
        term.assert_not_called()

    def test_windows_empty_match_never_builds_stop_process(self):
        fake_os = types.SimpleNamespace(name="nt", getpid=os.getpid)
        svc = self._svc(name="windows-mcp", port=14676)
        with mock.patch.object(core_service, "os", fake_os), \
                mock.patch.object(core, "load_config", return_value=[svc]) as load, \
                mock.patch.object(core, "run_ps") as run_ps:
            self.assertEqual(core_service.stop_service("/tmp/cfg.json", svc), [])
        load.assert_not_called()
        run_ps.assert_not_called()

    def test_windows_empty_match_with_task_has_no_stop_process(self):
        fake_os = types.SimpleNamespace(name="nt", getpid=os.getpid)
        svc = self._svc(name="windows-mcp task", port=14676, task="windows-mcp-task")
        with mock.patch.object(core_service, "os", fake_os), \
                mock.patch.object(core, "load_config", return_value=[svc]), \
                mock.patch.object(core, "run_ps") as run_ps:
            self.assertEqual(core_service.stop_service("/tmp/cfg.json", svc), [])
        run_ps.assert_called_once()
        script = run_ps.call_args[0][0]
        self.assertIn("Stop-ScheduledTask -TaskName 'windows-mcp-task'", script)
        self.assertNotIn("Stop-Process", script)


if __name__ == "__main__":
    unittest.main()
