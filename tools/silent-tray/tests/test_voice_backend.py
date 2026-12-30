"""Unit tests for voice.backend exclusive switching in silent-tray core.py."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core  # noqa: E402


class TestVoiceBackend(unittest.TestCase):
    def _write_cfg(self, path: Path, *, include_glassist: bool = True, backend: str = "builtin"):
        services = [
            {"name": "wakeword@control-chat-ui", "process": "python", "match": "wakeword.py", "port": 0, "task": ""}
        ]
        if include_glassist:
            services.append(
                {"name": "glassist", "process": "glassist", "match": "glassist", "port": 0, "task": ""}
            )
        cfg = {
            "services": services,
            "voice": {
                "backend": backend,
                "backends": {
                    "builtin": {"service": "wakeword@control-chat-ui"},
                    "glassist": {"service": "glassist"},
                },
            },
        }
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    def test_default_and_get(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "tray-config.json"
            p.write_text(json.dumps({"services": []}), encoding="utf-8")
            self.assertEqual(core.get_voice_backend(p), "builtin")
            self._write_cfg(p, backend="glassist")
            self.assertEqual(core.get_voice_backend(p), "glassist")

    def test_rejects_invalid_backend(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "tray-config.json"
            self._write_cfg(p)
            with self.assertRaises(ValueError):
                core.switch_voice_backend(p, "unknown")

    def test_exclusive_stop_before_start_and_persist(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "tray-config.json"
            self._write_cfg(p, include_glassist=True, backend="builtin")
            events = []

            def fake_stop(_cfg, svc):
                events.append(("stop", svc["name"]))

            def fake_start(svc):
                events.append(("start", svc["name"]))

            res = core.switch_voice_backend(p, "glassist", stop_fn=fake_stop, start_fn=fake_start)
            self.assertEqual(events, [("stop", "wakeword@control-chat-ui"), ("start", "glassist")])
            self.assertEqual(res["backend"], "glassist")
            self.assertEqual(res["stopped"], ["wakeword@control-chat-ui"])
            self.assertEqual(res["started"], "glassist")
            self.assertTrue(res["target_service_configured"])
            self.assertEqual(core.get_voice_backend(p), "glassist")

    def test_switch_when_glassist_service_missing(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "tray-config.json"
            self._write_cfg(p, include_glassist=False, backend="builtin")
            events = []
            res = core.switch_voice_backend(
                p,
                "glassist",
                stop_fn=lambda _c, s: events.append(("stop", s["name"])),
                start_fn=lambda s: events.append(("start", s["name"])),
            )
            self.assertEqual(events, [("stop", "wakeword@control-chat-ui")])
            self.assertIsNone(res["started"])
            self.assertFalse(res["target_service_configured"])
            self.assertEqual(core.get_voice_backend(p), "glassist")


    def test_ensure_starts_missing_glassist_and_stops_builtin(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "tray-config.json"
            self._write_cfg(p, include_glassist=True, backend="glassist")
            procs = [{"pid": 100, "name": "python.exe", "cmd": "python wakeword.py"}]
            events = []
            res = core.ensure_voice_backend(
                p,
                procs=procs,
                stop_fn=lambda _c, s: events.append(("stop", s["name"])),
                start_fn=lambda s: events.append(("start", s["name"])),
            )
            self.assertEqual(res["action"], "started")
            self.assertEqual(res["stopped"], ["wakeword@control-chat-ui"])
            self.assertEqual(events, [("stop", "wakeword@control-chat-ui"), ("start", "glassist")])

    def test_ensure_already_running_does_not_restart(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "tray-config.json"
            self._write_cfg(p, include_glassist=True, backend="glassist")
            procs = [{"pid": 200, "name": "GLaSSIST.exe", "cmd": "C:\\App\\GLaSSIST.exe"}]
            events = []
            res = core.ensure_voice_backend(
                p,
                procs=procs,
                stop_fn=lambda _c, s: events.append(("stop", s["name"])),
                start_fn=lambda s: events.append(("start", s["name"])),
            )
            self.assertEqual(res["action"], "already-running")
            self.assertEqual(events, [])

    def test_supervisor_and_cli_wire_voice_exclusivity(self):
        root = Path(__file__).resolve().parents[1]
        cli_text = (root / "cli.py").read_text(encoding="utf-8")
        tray_text = (root / "platform-windows" / "tray-status.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("voice-ensure", cli_text)
        self.assertIn("ensure_voice_backend", cli_text)
        self.assertIn("$inactiveVoice", tray_text)
        self.assertIn("$cfg.voice.backend", tray_text)


if __name__ == "__main__":
    unittest.main()
