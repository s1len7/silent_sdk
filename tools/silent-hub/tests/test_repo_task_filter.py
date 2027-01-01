# "예약 작업" 목록이 저장소(silent_sdk·tray-config.json) 소속 작업만 보여 주는지 검사한다.
# Windows 작업 스케줄러 루트의 무관한 타사 작업(OneDrive 등)은 빠지고, tray-config.json에
# 등록된 작업과 저장소 경로로 실행되는 작업은 하나도 빠지지 않고 남아야 한다.
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import core_status  # noqa: E402

REPO_CONFIG = HERE / "tray-config.json"
ONEDRIVE_REPORTING = "OneDrive Reporting Task-S-1-5-21-1608532400-754102118-1457078396-1000"
ONEDRIVE_STARTUP = "OneDrive Startup Task-S-1-5-21-1608532400-754102118-1457078396-1000"


def task(name, *actions, state="Ready", last=""):
    return {"name": name, "state": state, "last": last, "actions": list(actions)}


class RepoTaskFilterTest(unittest.TestCase):
    def _kept_names(self, tasks, config_path=str(REPO_CONFIG), roots=None):
        kept = core_status._repo_overview_tasks(tasks, config_path=config_path, roots=roots)
        return [item["name"] for item in kept], kept

    def test_onedrive_and_third_party_root_tasks_are_excluded(self):
        tasks = [
            task(ONEDRIVE_REPORTING,
                 r"C:\Program Files\Microsoft OneDrive\OneDrive.exe /background"),
            task(ONEDRIVE_STARTUP,
                 r"C:\Program Files\Microsoft OneDrive\OneDrive.exe /background",
                 r"C:\Users\user\AppData\Local\Microsoft\OneDrive\OneDrive.exe"),
            task("Adobe Acrobat Update Task",
                 r"C:\Program Files (x86)\Common Files\Adobe\ARM\1.0\AdobeARM.exe"),
            task("GoogleUpdateTaskMachineUA",
                 r"C:\Program Files (x86)\Google\Update\GoogleUpdate.exe /ua /installsource scheduler"),
        ]
        names, kept = self._kept_names(tasks)
        self.assertEqual(names, [])
        self.assertEqual(kept, [])

    def test_tray_config_registered_tasks_are_kept(self):
        names = core_status._repo_task_names(str(REPO_CONFIG))
        # tray-config.json의 taskName·services.task·periodicTasks.task·exemptTasks.task
        for expected in ("silent-hub", "PhoneBox NAS Tunnel", "SilentAgentAutoResumePoll",
                         "OpenUltron Server", "Sandbox", "OpenCode Service", "windows-mcp",
                         "scrcpy-connect", "silent-powertoys-sync", "silent_sdk-hermes-mobile"):
            self.assertIn(expected.lower(), names)
        # 실행 파일이 저장소 밖(외부 exe)이어도 등록된 이름이면 남는다
        tasks = [task(name.upper() if i % 2 else name,
                      r"C:\Windows\System32\cmd.exe /c something-outside")
                 for i, name in enumerate(sorted(names))]
        kept_names, _ = self._kept_names(tasks)
        self.assertEqual(sorted(kept_names), sorted(tasks[i]["name"] for i in range(len(tasks))))

    def test_actions_referencing_silent_sdk_path_are_kept(self):
        tasks = [
            task("Custom PowerShell Job",
                 {"execute": "powershell.exe",
                  "arguments": '-NoProfile -File "C:\\Users\\me\\silent_sdk\\tools\\silent-hub\\tray-status.ps1"',
                  "workingDirectory": ""}),
            task("Custom Working Dir",
                 {"execute": "python.exe", "arguments": "worker.py",
                  "workingDirectory": "C:\\Users\\me\\silent_sdk\\tools"}),
            task("Custom String Action",
                 "conhost.exe --headless powershell -File C:\\Users\\me\\SILENT_SDK\\tools\\x.ps1"),
        ]
        names, _ = self._kept_names(tasks)
        self.assertEqual(names, ["Custom PowerShell Job", "Custom Working Dir",
                                 "Custom String Action"])

    def test_repo_root_path_without_marker_is_kept(self):
        tasks = [
            task("Repo Worker", {"execute": "python", "arguments": "D:/Work/MyRepo/app/run.py"}),
            task("Other Worker", {"execute": "python", "arguments": "D:/Work/OtherRepo/app/run.py"}),
        ]
        names, _ = self._kept_names(tasks, roots=["D:/Work/MyRepo"])
        self.assertEqual(names, ["Repo Worker"])

    def test_repo_prefix_and_explicit_names_are_kept(self):
        tasks = [
            task("silent_sdk-new-task", r"C:\Windows\System32\cmd.exe"),
            task("silent-sdk-new-task", r"C:\Windows\System32\cmd.exe"),
            task("Happy CLI Daemon", r"C:\Program Files\nodejs\node.exe daemon"),
            task("agent-bridge", r"C:\Python\pythonw.exe middleware.py"),
            task("pickle-chat worker", r"C:\Windows\System32\conhost.exe --headless"),
            task("control-chat-ui worker", r"C:\Windows\System32\conhost.exe --headless"),
            task("bw-session-unlock", r"C:\Tools\bw.exe"),
            task("remote-bridge", r"C:\Windows\System32\conhost.exe --headless"),
            task("headless-duckapi", r"C:\Windows\System32\conhost.exe --headless"),
            task("OpenClaw Gateway", r"C:\Users\me\AppData\Roaming\npm\\openclaw.cmd"),
        ]
        names, _ = self._kept_names(tasks)
        self.assertEqual(names, [t["name"] for t in tasks])

    def test_overview_fields_are_unchanged(self):
        tasks = [{"name": "silent-hub", "state": "Running", "last": "01-01 15:12",
                  "actions": ["conhost.exe x"], "path": "\\"}]
        _, kept = self._kept_names(tasks)
        self.assertEqual(kept, [{"name": "silent-hub", "state": "Running",
                                 "last": "01-01 15:12"}])

    def test_config_read_failure_falls_back_to_path_and_names(self):
        with tempfile.TemporaryDirectory() as td:
            missing = str(Path(td) / "missing.json")
            self.assertEqual(core_status._repo_task_names(missing), set())
            tasks = [
                task(ONEDRIVE_REPORTING, r"C:\Program Files\Microsoft OneDrive\OneDrive.exe"),
                task("silent_sdk-manual", r"C:\Windows\System32\cmd.exe"),
                task("Path Job", r"powershell.exe -File C:\Users\me\silent_sdk\tools\run.ps1"),
            ]
            names, _ = self._kept_names(tasks, config_path=missing)
        self.assertEqual(names, ["silent_sdk-manual", "Path Job"])

    def test_windows_refresh_overview_filters_and_sorts(self):
        payload = {
            "tasks": [
                {"name": ONEDRIVE_REPORTING, "state": "Ready", "last": "01-01 15:19",
                 "actions": [r"C:\Program Files\Microsoft OneDrive\OneDrive.exe /background"]},
                {"name": "custom task", "state": "Ready", "last": "",
                 "actions": [r"powershell.exe -File C:\Users\me\silent_sdk\tools\run.ps1"]},
                {"name": "silent-hub", "state": "Running", "last": "01-01 15:12",
                 "actions": ["conhost.exe --headless powershell -File C:\\x.ps1"]},
            ],
            "processes": [{"name": "python.exe", "pid": 7, "mem": 5,
                           "cmd": "python silent_sdk/run.py", "parent": "", "started": ""}],
        }
        with mock.patch.object(core_status, "run_ps", return_value=json.dumps(payload)) as run:
            data = core_status._refresh_overview_windows()
        script = run.call_args[0][0]
        self.assertIn("$_.Actions", script)
        self.assertIn("$_.Execute", script)
        self.assertIn("$_.Arguments", script)
        self.assertIn("$_.WorkingDirectory", script)
        self.assertEqual([t["name"] for t in data["tasks"]], ["silent-hub", "custom task"])
        for item in data["tasks"]:
            self.assertEqual(sorted(item), ["last", "name", "state"])
        self.assertEqual(data["processes"][0]["summary"], "python run.py")
        self.assertNotIn("cmd", data["processes"][0])

    def test_windows_refresh_overview_accepts_single_task_object(self):
        payload = {
            "tasks": {"name": "silent-hub", "state": "Running", "last": "",
                      "actions": "conhost.exe --headless"},
            "processes": [],
        }
        with mock.patch.object(core_status, "run_ps", return_value=json.dumps(payload)):
            data = core_status._refresh_overview_windows()
        self.assertEqual(data["tasks"], [{"name": "silent-hub", "state": "Running", "last": ""}])

    def test_real_tray_config_is_used_by_default(self):
        saved = core.DEFAULT_CONFIG_PATH
        self.addCleanup(setattr, core, "DEFAULT_CONFIG_PATH", saved)
        core.DEFAULT_CONFIG_PATH = str(REPO_CONFIG)
        tasks = [task(ONEDRIVE_REPORTING, r"C:\Program Files\Microsoft OneDrive\OneDrive.exe"),
                 task("silent-hub", r"C:\Windows\System32\conhost.exe")]
        names = [t["name"] for t in core_status._repo_overview_tasks(tasks)]
        self.assertEqual(names, ["silent-hub"])


if __name__ == "__main__":
    unittest.main()
