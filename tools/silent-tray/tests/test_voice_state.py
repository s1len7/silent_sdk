# 공통 음성 상태 헬퍼(core.py)와 wakeword/TUI/monitor-server 연동 검사.
import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
from page_source import page_source  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "monitor_server_voice_state", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-voice-state-token"  # secret-ok


class VoiceStateCoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tray_dir = self.root / "tools" / "silent-tray"
        self.tray_dir.mkdir(parents=True)
        self.state_path = self.root / "tmp" / "voice-state.txt"

    def test_write_creates_tmp_dir_and_saves_utf8(self):
        self.assertFalse((self.root / "tmp").exists())
        path = core.write_voice_state("LISTENING", base_dir=str(self.tray_dir))
        self.assertEqual(Path(path), self.state_path)
        self.assertTrue(self.state_path.is_file())
        self.assertEqual(self.state_path.read_bytes(), b"LISTENING")
        self.assertEqual(self.state_path.read_text(encoding="utf-8"), "LISTENING")
        self.assertEqual(core.read_voice_state(base_dir=str(self.tray_dir)), "LISTENING")

    def test_voice_state_path_defaults_to_repo_tmp_and_is_normalized(self):
        path = core.voice_state_path()
        self.assertEqual(Path(path).name, "voice-state.txt")
        self.assertEqual(Path(path).parent.name, "tmp")
        self.assertNotIn("..", Path(path).parts)
        self.assertEqual(path, os.path.normpath(path))

    def test_read_voice_state_fresh_stale_invalid_missing(self):
        path = core.write_voice_state("PROCESSING", base_dir=str(self.tray_dir))
        self.assertEqual(
            core.read_voice_state(base_dir=str(self.tray_dir), max_age=30.0), "PROCESSING")

        old = time.time() - 31.0
        os.utime(path, (old, old))
        self.assertEqual(
            core.read_voice_state(base_dir=str(self.tray_dir), max_age=30.0), "IDLE")

        Path(path).write_text("BOGUS", encoding="utf-8")
        now = time.time()
        os.utime(path, (now, now))
        self.assertEqual(
            core.read_voice_state(base_dir=str(self.tray_dir), max_age=30.0), "IDLE")

        Path(path).unlink()
        self.assertEqual(
            core.read_voice_state(base_dir=str(self.tray_dir), max_age=30.0), "IDLE")

    def test_write_rejects_unknown_state(self):
        with self.assertRaises(ValueError):
            core.write_voice_state("TALKING", base_dir=str(self.tray_dir))

    def test_voice_states_constant(self):
        self.assertEqual(core.VOICE_STATES, ("IDLE", "LISTENING", "PROCESSING"))


class VoiceStateWiringTest(unittest.TestCase):
    def test_three_callers_use_core_helpers_not_hardcoded_path(self):
        cases = {
            "control-chat-ui/wakeword.py": "core.write_voice_state",
            "tui.py": "core.read_voice_state",
            "monitor-server.py": "core.read_voice_state",
        }
        for rel, marker in cases.items():
            text = (HERE / rel).read_text(encoding="utf-8")
            self.assertIn(marker, text, rel)
            self.assertNotIn("voice-state.txt", text, rel)

        tui_text = (HERE / "tui.py").read_text(encoding="utf-8")
        self.assertIn("core.VOICE_STATES", tui_text)

    def test_page_syncs_server_voice_state_without_overwriting_local_mic(self):
        page = page_source()
        self.assertIn("applyServerVoiceState(data.voice_state)", page)
        self.assertIn("applyServerVoiceState(monVoiceData.voice_state)", page)
        self.assertIn("localVoiceBusy", page)
        self.assertIn("state === 'SPEAKING'", page)


class VoiceStateApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        cfg = {
            "services": [],
            "voice": {
                "backend": "builtin",
                "backends": {
                    "builtin": {"service": "wakeword@control-chat-ui"},
                    "glassist": {"service": "glassist"},
                },
            },
        }
        self.config.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        auth = self.dir / "monitor-auth.json"
        handler = monitor_server.make_handler(str(self.config), TOKEN, str(auth), 0)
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

    def _get_json(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_api_voice_includes_voice_state(self):
        with mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core, "read_voice_state", return_value="LISTENING") as rv:
            data = self._get_json("/api/voice")
        self.assertEqual(data["voice_state"], "LISTENING")
        rv.assert_called()

    def test_api_frame_includes_voice_state(self):
        with mock.patch.object(core, "read_voice_state", return_value="PROCESSING"):
            data = self._get_json("/api/frame?view=main&w=80&h=24")
        self.assertEqual(data["voice_state"], "PROCESSING")


if __name__ == "__main__":
    unittest.main()
