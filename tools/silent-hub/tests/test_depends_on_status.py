"""서비스 dependsOn(상위 서비스 꺼짐 경고) 회귀 테스트.

하위 브리지(slack@agent-bridge 등)는 독립 프로세스로 돌지만, 상위 agent-bridge가
꺼져 있으면 자기 PID만 살아 있어도 `* OK`로 보였다. dependsOn을 설정한 서비스는
상위가 설정에 있고 꺼져 있을 때 dependencyDown=True가 되어 `! WARN` 배지와
`· 상위 꺼짐 (<상위명>)` 문구로 표시되어야 한다. 기존 서비스의 표시는 바뀌지 않는다.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent
for path in (str(HERE), str(TESTS)):
    if path not in sys.path:
        sys.path.insert(0, path)

import core  # noqa: E402
import core_status  # noqa: E402
import tui  # noqa: E402
import tui_pages  # noqa: E402
from tui_monitor import _status_badge  # noqa: E402
from test_tray_config_schema import load_schema, validate  # noqa: E402

CONFIG_PATH = HERE / "tray-config.json"
CHILD_BRIDGES = (
    "slack@agent-bridge",
    "agentpeerchat@agent-bridge",
    "discord@agent-bridge",
    "reason@agent-bridge",
)


def _load_repo_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))


def _svc_by_name(config, name):
    return next(s for s in config["services"] if s["name"] == name)


class DependsOnSchemaTest(unittest.TestCase):
    def test_schema_accepts_depends_on_pointer(self):
        schema = load_schema()
        sample = {
            "services": [
                {"name": "agent-bridge", "port": 14674},
                {"name": "child", "process": "node", "match": "bridge.mjs", "port": 0,
                 "dependsOn": "agent-bridge"},
            ]
        }
        self.assertEqual(validate(sample, schema), [])

    def test_schema_rejects_empty_or_non_string_depends_on(self):
        schema = load_schema()
        for value in ("", "   ", 5, True, None, ["agent-bridge"]):
            case = {"services": [{"name": "child", "port": 0, "match": "x",
                                  "dependsOn": value}]}
            with self.subTest(value=value):
                self.assertNotEqual(validate(case, schema), [])

    def test_repo_config_child_bridges_point_to_existing_parent(self):
        config = _load_repo_config()
        names = {s["name"] for s in config["services"]}
        self.assertIn("agent-bridge", names)
        for name in CHILD_BRIDGES:
            with self.subTest(service=name):
                self.assertEqual(_svc_by_name(config, name).get("dependsOn"), "agent-bridge")
        self.assertFalse(_svc_by_name(config, "agent-bridge").get("dependsOn"))
        for svc in config["services"]:
            dep = svc.get("dependsOn")
            if dep:
                self.assertIn(dep, names, svc["name"])

    def test_load_config_passes_depends_on_through(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tray-config.json"
            path.write_text(json.dumps({"services": [
                {"name": "parent", "port": 1111},
                {"name": "child", "port": 0, "match": "child.py", "dependsOn": "parent"},
                {"name": "plain", "port": 0, "match": "plain.py"},
            ]}), encoding="utf-8")
            loaded = {s["name"]: s for s in core.load_config(str(path))}
        self.assertEqual(loaded["child"]["dependsOn"], "parent")
        self.assertEqual(loaded["plain"]["dependsOn"], "")
        self.assertEqual(loaded["parent"]["dependsOn"], "")


PARENT_SVC = {"name": "agent-bridge", "process": "pythonw", "match": "middleware.py",
              "port": 14674, "task": ""}
CHILD_SVC = {"name": "slack@agent-bridge", "process": "node",
             "match": "agent-bridge\\slack\\bridge.mjs", "port": 0, "task": "",
             "dependsOn": "agent-bridge"}
CHILD_PROC = [{"pid": 11, "name": "node", "cmd": "node agent-bridge\\slack\\bridge.mjs"}]


class BuildStatusDependsOnTest(unittest.TestCase):
    def _build(self, services, procs, up_ports):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "tray-config.json"
        path.write_text(json.dumps({"appName": "silent-hub", "services": services}),
                        encoding="utf-8")
        with mock.patch.object(core, "list_processes", return_value=list(procs)), \
                mock.patch.object(core_status, "task_states", return_value={}), \
                mock.patch.object(core_status, "port_ok", side_effect=lambda port: port in up_ports), \
                mock.patch.object(core_status, "overview", return_value={"tasks": [], "processes": []}), \
                mock.patch.object(core, "get_version", return_value="0"):
            status = core_status.build_status(str(path), force=True, include_overview=False)
        return {s["name"]: s for s in status["services"]}, status

    def test_parent_down_marks_running_child_dependency_down(self):
        by_name, _ = self._build([PARENT_SVC, CHILD_SVC], CHILD_PROC, set())
        parent, child = by_name["agent-bridge"], by_name["slack@agent-bridge"]
        self.assertFalse(parent["alive"])
        self.assertFalse(parent["dependencyDown"])
        self.assertEqual(parent["dependsOn"], "")
        self.assertTrue(child["alive"])
        self.assertTrue(child["dependencyDown"])
        self.assertEqual(child["dependsOn"], "agent-bridge")

    def test_parent_up_clears_dependency_down(self):
        by_name, _ = self._build(
            [PARENT_SVC, CHILD_SVC], CHILD_PROC, {14674})
        self.assertTrue(by_name["agent-bridge"]["alive"])
        self.assertTrue(by_name["slack@agent-bridge"]["alive"])
        self.assertFalse(by_name["slack@agent-bridge"]["dependencyDown"])

    def test_missing_parent_or_no_depends_on_is_not_down(self):
        ghost = {"name": "ghost-child", "process": "node", "match": "bridge.mjs",
                 "port": 0, "task": "", "dependsOn": "no-such-service"}
        plain = {"name": "plain", "process": "node", "match": "bridge.mjs",
                 "port": 0, "task": ""}
        by_name, _ = self._build([ghost, plain], CHILD_PROC, set())
        self.assertFalse(by_name["ghost-child"]["dependencyDown"])
        self.assertFalse(by_name["plain"]["dependencyDown"])
        self.assertEqual(by_name["plain"]["dependsOn"], "")

    def test_down_child_with_down_parent_also_reports_dependency_down(self):
        by_name, _ = self._build([PARENT_SVC, CHILD_SVC], [], set())
        self.assertFalse(by_name["slack@agent-bridge"]["alive"])
        self.assertTrue(by_name["slack@agent-bridge"]["dependencyDown"])


class DependsOnDisplayTest(unittest.TestCase):
    def _status(self):
        return {
            "services": [
                {"name": "agent-bridge", "alive": False, "port": 14674, "portOk": False,
                 "task": "", "taskState": "", "expectedOff": False, "pids": [],
                 "dependsOn": "", "dependencyDown": False},
                {"name": "slack@agent-bridge", "alive": True, "port": 0, "portOk": True,
                 "task": "", "taskState": "", "expectedOff": False, "pids": [11],
                 "dependsOn": "agent-bridge", "dependencyDown": True},
            ],
            "ssh": {"state": "none", "devices": []},
            "version": {"label": "v1"},
            "appName": "silent-hub",
        }

    def test_badge_warns_when_dependency_down(self):
        child = self._status()["services"][1]
        self.assertEqual(_status_badge(child), "! WARN")
        child_ok = dict(child, dependencyDown=False)
        self.assertEqual(_status_badge(child_ok), "* OK  ")
        plain = dict(child, dependsOn="", dependencyDown=False)
        self.assertEqual(_status_badge(plain), "* OK  ")

    def test_services_page_shows_warn_and_parent_note(self):
        frame = tui_pages.render_page_frame("services", self._status(),
                                            width=100, height=20, color=False)
        child_line = next(ln for ln in frame.splitlines() if "slack@agent-bridge" in ln)
        self.assertIn("! WARN", child_line)
        self.assertIn("상위 꺼짐 (agent-bridge)", child_line)
        self.assertNotIn("* OK", child_line)

    def test_monitor_wide_card_and_narrow_show_parent_note(self):
        status = self._status()
        wide = tui.render_frame(status, selected=1, color=False,
                                max_width=110, max_height=24)
        self.assertIn("상위 꺼짐 (agent-bridge)", wide)
        self.assertIn("WARN 1", wide)
        self.assertIn("UP 0/2", wide)
        card = tui.render_frame(status, selected=1, color=False,
                                max_width=44, max_height=40)
        self.assertIn("상위 꺼짐 (agent-bridge)", card)
        narrow = tui.render_frame(status, selected=1, color=False,
                                  max_width=44, max_height=14)
        self.assertIn("상위 꺼짐 (agent-bridge)", narrow)

    def test_monitor_without_dependency_down_is_unchanged(self):
        status = self._status()
        status["services"][0].update({"alive": True, "portOk": True, "pids": [10]})
        status["services"][1].update({"dependencyDown": False})
        frame = tui.render_frame(status, selected=1, color=False,
                                 max_width=110, max_height=24)
        self.assertNotIn("상위 꺼짐", frame)
        self.assertIn("UP 2/2", frame)
        self.assertNotIn("WARN 1", frame)


if __name__ == "__main__":
    unittest.main()
