# 음성 백엔드 GUI/CLI 전환 테스트:
# cli.py voice-status/voice-switch, monitor-server.py GET/POST /api/voice,
# web/page.html 음성 전환 UI, tray-status.ps1 트레이 메뉴 항목을 확인한다.
import importlib.util
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import cli  # noqa: E402
import core  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "monitor_server", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-voice-token"


def write_voice_config(path: Path, backend: str = "builtin") -> None:
    cfg = {
        "services": [
            {
                "name": "wakeword@control-chat-ui",
                "process": "python",
                "match": "wakeword.py",
                "port": 0,
                "task": "",
                "launch": {"file": "powershell", "args": "-File wakeword.ps1"},
            },
            {
                "name": "glassist",
                "process": "GLaSSIST",
                "match": "GLaSSIST.exe",
                "port": 0,
                "task": "",
                "launch": {"file": "powershell", "args": "-File glassist.ps1"},
            },
        ],
        "voice": {
            "backend": backend,
            "backends": {
                "builtin": {"service": "wakeword@control-chat-ui"},
                "glassist": {"service": "glassist"},
            },
        },
    }
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


class VoiceCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = Path(self.tmp.name) / "tray-config.json"
        write_voice_config(self.config, "builtin")

    def test_voice_status_json_reports_backends_and_running(self):
        procs = [{"pid": 10, "name": "python.exe", "cmd": "python wakeword.py --profile muse"}]
        buf = io.StringIO()
        with mock.patch.object(core, "list_processes", return_value=procs), redirect_stdout(buf):
            rc = cli.main(["--config", str(self.config), "voice-status", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["backend"], "builtin")
        self.assertEqual(data["allowed"], ["builtin", "glassist"])
        by_name = {b["name"]: b for b in data["backends"]}
        self.assertEqual(by_name["builtin"]["service"], "wakeword@control-chat-ui")
        self.assertTrue(by_name["builtin"]["configured"])
        self.assertTrue(by_name["builtin"]["running"])
        self.assertTrue(by_name["builtin"]["active"])
        self.assertEqual(by_name["glassist"]["service"], "glassist")
        self.assertFalse(by_name["glassist"]["running"])
        self.assertFalse(by_name["glassist"]["active"])

    def test_voice_status_text(self):
        buf = io.StringIO()
        with mock.patch.object(core, "list_processes", return_value=[]), redirect_stdout(buf):
            rc = cli.main(["--config", str(self.config), "voice-status"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("voice backend: builtin", out)
        self.assertIn("[*] builtin", out)
        self.assertIn("[ ] glassist", out)
        self.assertIn("wakeword@control-chat-ui", out)

    def test_voice_switch_exclusive_order_and_persist(self):
        events = []

        def fake_stop(_cfg, svc):
            events.append(("stop", svc["name"]))

        def fake_start(svc):
            events.append(("start", svc["name"]))
            return "started"

        buf = io.StringIO()
        with mock.patch.object(core, "stop_service", side_effect=fake_stop), \
                mock.patch.object(core, "start_service", side_effect=fake_start), \
                redirect_stdout(buf):
            rc = cli.main(["--config", str(self.config), "--json", "voice-switch", "glassist"])
        self.assertEqual(rc, 0)
        self.assertEqual(events, [("stop", "wakeword@control-chat-ui"), ("start", "glassist")])
        data = json.loads(buf.getvalue())
        self.assertEqual(data["backend"], "glassist")
        self.assertEqual(data["stopped"], ["wakeword@control-chat-ui"])
        self.assertEqual(data["started"], "glassist")
        self.assertEqual(core.get_voice_backend(self.config), "glassist")

    def test_voice_switch_text_output(self):
        with mock.patch.object(core, "stop_service"), mock.patch.object(core, "start_service"):
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["--config", str(self.config), "voice-switch", "glassist"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("voice backend switched: glassist", out)
        self.assertIn("stopped: wakeword@control-chat-ui", out)
        self.assertIn("started: glassist", out)

    def test_voice_switch_invalid_backend_fails_cleanly(self):
        err = io.StringIO()
        with redirect_stderr(err):
            rc = cli.main(["--config", str(self.config), "voice-switch", "unknown"])
        self.assertNotEqual(rc, 0)
        self.assertIn("unsupported voice backend", err.getvalue())
        self.assertEqual(core.get_voice_backend(self.config), "builtin")

    def test_voice_ensure_text_output_uses_core_result_keys(self):
        res = {"backend": "glassist", "service": "glassist",
               "action": "started", "stopped": ["wakeword@control-chat-ui"]}
        buf = io.StringIO()
        with mock.patch.object(core, "ensure_voice_backend", return_value=res), redirect_stdout(buf):
            rc = cli.main(["--config", str(self.config), "voice-ensure"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("voice=glassist", out)
        self.assertIn("service=glassist", out)
        self.assertIn("action=started", out)
        self.assertIn("stopped=wakeword@control-chat-ui", out)

    def test_voice_ensure_text_output_handles_not_configured(self):
        res = {"backend": "builtin", "service": None,
               "action": "not-configured", "stopped": []}
        buf = io.StringIO()
        with mock.patch.object(core, "ensure_voice_backend", return_value=res), redirect_stdout(buf):
            rc = cli.main(["--config", str(self.config), "voice-ensure"])
        self.assertEqual(rc, 0)
        self.assertIn("service=-", buf.getvalue())
        self.assertIn("stopped=-", buf.getvalue())


class VoiceApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        write_voice_config(self.config, "builtin")
        self.auth = self.dir / "monitor-auth.json"
        handler = monitor_server.make_handler(str(self.config), TOKEN, str(self.auth), 0)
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

    def _request(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_get_voice_open_like_status(self):
        procs = [{"pid": 11, "name": "python.exe", "cmd": "python wakeword.py"}]
        with mock.patch.object(core, "list_processes", return_value=procs):
            status, data = self._request("GET", "/api/voice")
        self.assertEqual(status, 200)
        self.assertEqual(data["backend"], "builtin")
        self.assertEqual(data["allowed"], ["builtin", "glassist"])
        self.assertFalse(data["authenticated"])
        by_name = {b["name"]: b for b in data["backends"]}
        self.assertEqual(by_name["builtin"]["service"], "wakeword@control-chat-ui")
        self.assertTrue(by_name["builtin"]["running"])
        self.assertFalse(by_name["glassist"]["running"])

    def test_get_voice_with_token_authenticated(self):
        with mock.patch.object(core, "list_processes", return_value=[]):
            status, data = self._request("GET", "/api/voice?t=" + TOKEN)
        self.assertEqual(status, 200)
        self.assertTrue(data["authenticated"])

    def test_post_voice_switch_with_token(self):
        events = []

        def fake_stop(_cfg, svc):
            events.append(("stop", svc["name"]))

        def fake_start(svc):
            events.append(("start", svc["name"]))
            return "started"

        with mock.patch.object(core, "stop_service", side_effect=fake_stop), \
                mock.patch.object(core, "start_service", side_effect=fake_start):
            status, data = self._request("POST", "/api/voice?t=" + TOKEN,
                                         {"backend": "glassist"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["backend"], "glassist")
        self.assertEqual(data["stopped"], ["wakeword@control-chat-ui"])
        self.assertEqual(data["started"], "glassist")
        self.assertEqual(events, [("stop", "wakeword@control-chat-ui"), ("start", "glassist")])
        self.assertEqual(core.get_voice_backend(self.config), "glassist")

    def test_post_voice_invalid_backend_400(self):
        with mock.patch.object(core, "stop_service") as stop_mock, \
                mock.patch.object(core, "start_service") as start_mock:
            status, data = self._request("POST", "/api/voice?t=" + TOKEN,
                                         {"backend": "unknown"})
        self.assertEqual(status, 400)
        self.assertIn("unsupported backend", data["error"])
        stop_mock.assert_not_called()
        start_mock.assert_not_called()
        self.assertEqual(core.get_voice_backend(self.config), "builtin")

    def test_post_voice_missing_backend_400(self):
        status, _data = self._request("POST", "/api/voice?t=" + TOKEN, {})
        self.assertEqual(status, 400)

    def test_post_voice_requires_auth_same_as_start_stop(self):
        status_voice, data_voice = self._request("POST", "/api/voice", {"backend": "glassist"})
        status_start, data_start = self._request("POST", "/api/start", {"name": "glassist"})
        self.assertEqual(status_voice, 401)
        self.assertEqual(status_voice, status_start)
        self.assertEqual(data_voice["error"], "unauthorized")
        self.assertEqual(data_start["error"], "unauthorized")
        self.assertEqual(core.get_voice_backend(self.config), "builtin")

    def test_post_start_and_stop_invalidate_core_cache(self):
        self.addCleanup(core._cache.update, {"data": None})
        core._cache["data"] = {"stale": True}
        with mock.patch.object(monitor_server, "start_service", return_value="started"):
            status, data = self._request("POST", "/api/start?t=" + TOKEN, {"name": "glassist"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertIsNone(core._cache["data"])
        core._cache["data"] = {"stale": True}
        with mock.patch.object(monitor_server, "stop_service", return_value=[42]):
            status, data = self._request("POST", "/api/stop?t=" + TOKEN, {"name": "glassist"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertIsNone(core._cache["data"])


class VoicePageAndTrayTest(unittest.TestCase):
    def test_page_has_voice_switch_ui_in_settings_tab(self):
        page = (HERE / "web" / "page.html").read_text(encoding="utf-8")
        settings = page[page.index('<div id="settings">'):page.index('<script>')]
        self.assertIn('id="setVoice"', settings)
        self.assertIn('data-voice="builtin"', settings)
        self.assertIn('data-voice="glassist"', settings)
        self.assertIn('id="setVoiceMsg"', settings)
        self.assertIn('id="setVoiceInfo"', settings)
        self.assertIn("음성 백엔드", settings)
        self.assertIn("내장 음성 (builtin)", settings)
        self.assertIn("GLaSSIST (glassist)", settings)
        self.assertIn("fetch('/api/voice')", page)
        self.assertIn("fetch('/api/voice', { method: 'POST'", page)
        self.assertIn("monVoiceSwitch", page)
        # 구 GUI Monitor 탭의 음성 UI 는 settings 밖(#main)에 남아 있지 않다
        main = page[page.index('<div id="main">'):page.index('<div id="m11">')]
        self.assertNotIn('data-voice=', main)

    def test_voice_section_uses_no_external_resources(self):
        page = (HERE / "web" / "page.html").read_text(encoding="utf-8")
        start = page.index('id="setVoice"')
        end = page.index('id="setPrevView"')
        section = page[start:end]
        self.assertNotIn("http://", section)
        self.assertNotIn("https://", section)
        self.assertNotIn("<link", section)
        self.assertNotIn("<script src", section)

    def test_tray_menu_has_voice_switch(self):
        path = HERE / "platform-windows" / "tray-status.ps1"
        raw = path.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"\r\n", raw)
        text = raw.decode("utf-8-sig")
        self.assertIn("function Get-VoiceBackend", text)
        self.assertIn("Get-VoiceBackend", text)
        self.assertIn("음성 백엔드", text)
        self.assertIn("voice-switch $backend", text)
        self.assertIn("$voiceItem.Checked = ($voiceBackend -eq $voiceTarget)", text)
        self.assertIn("voice=$voiceBackend", text)


if __name__ == "__main__":
    unittest.main()
