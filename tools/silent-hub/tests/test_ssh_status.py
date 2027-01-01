# read_ssh_status: fresh / stale / none 판정과 장비 목록 전달을 확인한다.
# VM -> desktop SSH가 끊기면 ssh-status.json 갱신이 멈추므로,
# 오래된 파일(stale)이 곧 끊김 신호다.
import importlib.util
import json
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "monitor_server", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)
from page_source import page_source  # noqa: E402

import core  # noqa: E402
import tui_pages  # noqa: E402


class SshStatusTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        self.config.write_text(json.dumps(
            {"sshStatus": {"file": "ssh-status.json",
                           "staleSeconds": 180}}), encoding="utf-8")
        self._here = monitor_server.HERE
        monitor_server.HERE = str(self.dir)
        self.addCleanup(setattr, monitor_server, "HERE", self._here)

    def write_status(self, age_seconds):
        (self.dir / "ssh-status.json").write_text(json.dumps({
            "source": "muse-vm",
            "updatedAt": int(time.time()) - age_seconds,
            "devices": [
                {"name": "desktop", "ok": True, "ms": 123, "error": ""},
                {"name": "samsung", "ok": False, "ms": 8000,
                 "error": "timeout"},
            ],
        }), encoding="utf-8")

    def test_fresh(self):
        self.write_status(30)
        status = monitor_server.read_ssh_status(str(self.config))
        self.assertEqual(status["state"], "fresh")
        self.assertEqual([d["name"] for d in status["devices"]],
                         ["desktop", "samsung"])
        self.assertTrue(status["devices"][0]["ok"])
        self.assertFalse(status["devices"][1]["ok"])

    def test_stale(self):
        self.write_status(600)
        status = monitor_server.read_ssh_status(str(self.config))
        self.assertEqual(status["state"], "stale")
        self.assertGreaterEqual(status["ageSeconds"], 600)

    def test_none_when_missing(self):
        status = monitor_server.read_ssh_status(str(self.config))
        self.assertEqual(status["state"], "none")
        self.assertEqual(status["devices"], [])

    def test_page_has_ssh_section(self):
        # SSH 상태는 Monitor 내장 DOM이 아니라 독립 TUI 페이지(ssh 뷰)로 렌더한다
        page = page_source()
        self.assertNotIn('id="monSsh"', page)
        self.assertIn("ssh", core.VIEW_ORDER)
        self.assertEqual(tui_pages.PAGE_TITLES["ssh"], "장비별 SSH 상태")
        self.write_status(30)
        ssh = monitor_server.read_ssh_status(str(self.config))
        frame = tui_pages.render_page_frame("ssh", {"ssh": ssh}, width=100, height=20, color=False)
        self.assertIn("[장비별 SSH 상태]", frame)
        self.assertIn("desktop", frame)
        self.assertIn("SSH 연결됨", frame)
        self.assertIn("samsung", frame)
        self.assertIn("SSH 실패", frame)


if __name__ == "__main__":
    unittest.main()
