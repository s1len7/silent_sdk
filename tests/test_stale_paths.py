"""Stale default path regression tests for tools."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StalePathRegressionTest(unittest.TestCase):
    def test_poll_worker_default_relay_config_path_points_to_silent_tray(self):
        worker = ROOT / "tools" / "agent-auto-resume" / "poll-worker.ps1"
        text = worker.read_text(encoding="utf-8-sig")
        self.assertIn("'..\\silent-tray\\agent-bridge\\config.json'", text)
        bridge_dir = (worker.parent / ".." / "silent-tray" / "agent-bridge").resolve()
        self.assertTrue((bridge_dir / "config.example.json").is_file())


if __name__ == "__main__":
    unittest.main()
