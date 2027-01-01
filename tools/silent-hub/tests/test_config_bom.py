"""UTF-8 BOM이 붙은 tray-config.json 회귀 테스트.

PowerShell 5.1이 저장한 설정 파일은 UTF-8 BOM으로 시작한다.
tray-config.json을 읽는 모든 Python 리더가 encoding="utf-8-sig"로
파싱 오류 없이 읽어야 한다.
"""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import connections  # noqa: E402
import core  # noqa: E402

spec = importlib.util.spec_from_file_location("monitor_server_bom", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)


def write_bom_json(path: Path, data: dict) -> None:
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(data).encode("utf-8"))


class TrayConfigBomTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        write_bom_json(self.config, {
            "monitorPort": 9123,
            "monitor": {
                "tailscaleAllowedUsers": ["Me@Example.com"],
                "allowOsAuth": True,
            },
            "services": [{"name": "dummy", "port": 9456}],
        })

    def test_core_readers(self):
        self.assertEqual(core.monitor_port(str(self.config)), 9123)
        self.assertEqual(core.load_config(str(self.config))[0]["name"], "dummy")
        self.assertIsInstance(core._load_raw_config(str(self.config)), dict)

    def test_monitor_server_readers(self):
        with mock.patch.dict(os.environ, {"TAILSCALE_ALLOWED_USERS": ""}):
            self.assertEqual(
                monitor_server.load_tailscale_allowed_users(str(self.config)),
                {"me@example.com"},
            )
        self.assertTrue(monitor_server.load_os_auth_enabled(str(self.config)))

    def test_monitor_server_service_port(self):
        fake = self.dir / "monitor-server.py"
        with mock.patch.object(monitor_server, "__file__", str(fake)):
            self.assertEqual(monitor_server._service_port("dummy"), 9456)

    def test_connections_known_ports(self):
        fake = self.dir / "connections.py"
        with mock.patch.object(connections, "__file__", str(fake)):
            ports = connections._known_ports()
        self.assertEqual(ports[9456], "dummy")
        self.assertEqual(ports[9123], "silent-hub")


if __name__ == "__main__":
    unittest.main()
