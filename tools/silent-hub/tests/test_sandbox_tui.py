"""Windows Sandbox TUI Services 항목 회귀 테스트.

샌드박스는 tray-config.json services(트레이 메뉴·감독 대상)에 넣지 않고
build_status의 별도 sandbox 키로만 싣는다. TUI Monitor·Services 페이지
맨 아래에 상태(실행 중/꺼짐)와 Enter/s 실행 항목으로 보여 준다.
"""
import importlib.util
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import core_status  # noqa: E402
import tui  # noqa: E402
from tui_pages import render_page_frame  # noqa: E402


def _status(sandbox_alive):
    return {
        "services": [{
            "name": "Dummy Service", "alive": True, "port": 0,
            "portOk": True, "task": "", "taskState": "",
            "expectedOff": False, "pids": [10],
        }],
        "sandbox": core.sandbox_entry(
            [{"pid": 42, "name": "WindowsSandboxServer.exe", "cmd": ""}]
            if sandbox_alive else [], "Ready"),
        "ssh": {}, "version": {"label": "v1"}, "appName": "silent-hub",
    }


class SandboxEntryTest(unittest.TestCase):
    def test_alive_and_off(self):
        alive = core.sandbox_entry(
            [{"pid": 42, "name": "WindowsSandboxRemoteSession.exe", "cmd": ""},
             {"pid": 43, "name": "codex-windows-sandbox-service.exe", "cmd": ""}],
            "Ready")
        self.assertTrue(alive["alive"])
        self.assertEqual(alive["pids"], [42])
        self.assertFalse(alive["expectedOff"])
        off = core.sandbox_entry([], "Ready")
        self.assertFalse(off["alive"])
        # 꺼짐은 장애(DOWN)가 아니라 의도적 꺼짐으로 본다
        self.assertTrue(off["expectedOff"])

    def test_start_sandbox_already_running_does_not_launch(self):
        procs = [{"pid": 42, "name": "WindowsSandboxServer.exe", "cmd": ""}]
        with mock.patch.object(core, "list_processes", return_value=procs), \
                mock.patch.object(core, "start_service") as start:
            self.assertEqual(core.start_sandbox(), "already-running")
            start.assert_not_called()

    def test_start_sandbox_off_starts_scheduled_task(self):
        with mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core, "start_service",
                                  return_value="started") as start:
            self.assertEqual(core.start_sandbox(), "started")
            target = start.call_args[0][0]
            self.assertEqual(target["task"], "Sandbox")
            self.assertEqual(target["name"], core.SANDBOX_NAME)


class SandboxStatusTest(unittest.TestCase):
    def test_build_status_keeps_sandbox_out_of_services(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "tray-config.json"
            config.write_text(json.dumps({
                "appName": "silent-hub", "taskName": "silent-hub",
                "services": [{"name": "Dummy Service", "process": "python",
                              "match": "dummy", "port": 0, "task": ""}],
            }), encoding="utf-8")
            procs = [{"pid": 42, "name": "WindowsSandboxServer.exe",
                      "cmd": "WindowsSandboxServer.exe"}]
            core_status._cache.update({"at": 0.0, "data": None})
            with mock.patch.object(core, "list_processes",
                                   return_value=procs) as listed, \
                    mock.patch.object(core_status, "task_states",
                                      return_value={"Sandbox": "Ready"}), \
                    mock.patch.object(core_status, "overview",
                                      return_value={"tasks": [],
                                                    "processes": []}):
                status = core.build_status(str(config), force=True,
                                           base_dir=tmp,
                                           include_overview=False)
            # 트레이 메뉴가 쓰는 services에는 샌드박스가 없다
            self.assertEqual([s["name"] for s in status["services"]],
                             ["Dummy Service"])
            self.assertTrue(status["sandbox"]["alive"])
            self.assertEqual(status["sandbox"]["taskState"], "Ready")
            # 프로세스 조회 한 번에 샌드박스 프로세스도 함께 묻는다
            asked = listed.call_args[0][0]
            self.assertIn("WindowsSandboxServer", asked)


class SandboxRenderTest(unittest.TestCase):
    def test_monitor_shows_sandbox_off_with_run_hint(self):
        frame = tui.render_frame(_status(False), selected=1, color=False,
                                 max_width=100, max_height=24)
        self.assertIn("Windows Sandbox", frame)
        self.assertIn("Off", frame)
        self.assertIn("샌드박스 꺼짐", frame)
        self.assertIn("[Enter] 실행", frame)

    def test_monitor_shows_sandbox_running(self):
        frame = tui.render_frame(_status(True), selected=1, color=False,
                                 max_width=100, max_height=24)
        self.assertIn("Windows Sandbox", frame)
        self.assertIn("Running", frame)
        self.assertIn("샌드박스 실행 중", frame)
        self.assertIn("[Enter] 이미 실행 중", frame)

    def test_services_page_shows_sandbox(self):
        off = render_page_frame("services", _status(False),
                                width=100, height=20, color=False)
        self.assertIn("Windows Sandbox", off)
        self.assertIn("꺼짐", off)
        self.assertIn("[Enter] 실행", off)
        alive = render_page_frame("services", _status(True),
                                  width=100, height=20, color=False)
        self.assertIn("실행 중", alive)
        self.assertIn("[Enter] 이미 실행 중", alive)


class SandboxApiTest(unittest.TestCase):
    """웹 페이지 Enter가 샌드박스 행에서 부르는 /api/start·/api/stop 계약."""
    TOKEN = "test-sandbox-token"  # secret-ok

    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "monitor_server_sandbox", HERE / "monitor-server.py")
        self.server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.server)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        config = self.dir / "tray-config.json"
        config.write_text(json.dumps({
            "appName": "silent-hub", "services": [],
        }), encoding="utf-8")
        handler = self.server.make_handler(
            str(config), self.TOKEN, str(self.dir / "monitor-auth.json"), 0)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)
        host, port = self.httpd.server_address[:2]
        self.base = "http://%s:%d" % (host, port)

    def _stop_server(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _post(self, path, body):
        req = urllib.request.Request(
            self.base + path + "?t=" + self.TOKEN,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_start_routes_sandbox_to_start_sandbox(self):
        with mock.patch.object(core, "start_sandbox", return_value="started") as start:
            status, data = self._post("/api/start", {"name": core.SANDBOX_NAME})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["state"], "started")
        start.assert_called_once_with()

    def test_stop_does_not_close_sandbox(self):
        with mock.patch.object(core, "start_sandbox") as start:
            status, data = self._post("/api/stop", {"name": core.SANDBOX_NAME})
        self.assertEqual(status, 400)
        self.assertIn("sandbox", data["error"])
        start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
