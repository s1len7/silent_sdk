"""Unit tests for tools/cron-watch/watch.py."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

MODULE_PATH = Path(__file__).resolve().parents[1] / "watch.py"
SPEC = importlib.util.spec_from_file_location("cron_watch", MODULE_PATH)
assert SPEC and SPEC.loader
watch = importlib.util.module_from_spec(SPEC)
sys.modules["cron_watch"] = watch
SPEC.loader.exec_module(watch)


class CronWatchTests(unittest.TestCase):
    def test_parse_meminfo(self) -> None:
        sample = "MemTotal:       1000000 kB\nMemFree:         200000 kB\nMemAvailable:    250000 kB\n"
        self.assertAlmostEqual(watch.parse_meminfo(sample), 75.0, places=3)

    def test_edge_triggered_transitions_only(self) -> None:
        cfg = {
            "http_checks": [{"name": "api", "url": "https://example.com"}],
            "disk_checks": [{"name": "root", "path": "/", "max_percent": 85}],
        }
        # First run: both ok -> quiet (no alert spam)
        state1, ev1 = watch.evaluate_checks(
            cfg,
            {},
            runners={
                "http": lambda _: (True, "HTTP 200"),
                "disk": lambda _: (True, "40.0% used (limit 85%)"),
                "memory": lambda _: (True, "50.0% used"),
                "ssl": lambda _: (True, "60.0 days left"),
            },
        )
        self.assertEqual(ev1, [])

        # Second run: api fails -> 1 ALERT
        state2, ev2 = watch.evaluate_checks(
            cfg,
            state1,
            runners={
                "http": lambda _: (False, "HTTP 502"),
                "disk": lambda _: (True, "40.0% used (limit 85%)"),
                "memory": lambda _: (True, "50.0% used"),
                "ssl": lambda _: (True, "60.0 days left"),
            },
        )
        self.assertEqual(len(ev2), 1)
        self.assertEqual(ev2[0]["to"], "alert")

        # Third run: api still failing -> 0 events (no spam)
        state3, ev3 = watch.evaluate_checks(
            cfg,
            state2,
            runners={
                "http": lambda _: (False, "HTTP 502"),
                "disk": lambda _: (True, "40.0% used (limit 85%)"),
                "memory": lambda _: (True, "50.0% used"),
                "ssl": lambda _: (True, "60.0 days left"),
            },
        )
        self.assertEqual(ev3, [])

        # Fourth run: api recovers -> 1 RECOVERY
        _, ev4 = watch.evaluate_checks(
            cfg,
            state3,
            runners={
                "http": lambda _: (True, "HTTP 200"),
                "disk": lambda _: (True, "40.0% used (limit 85%)"),
                "memory": lambda _: (True, "50.0% used"),
                "ssl": lambda _: (True, "60.0 days left"),
            },
        )
        self.assertEqual(len(ev4), 1)
        self.assertEqual(ev4[0]["to"], "ok")

    def test_first_run_alert_emits_immediately(self) -> None:
        cfg = {"ssl_checks": [{"name": "edge", "host": "example.com", "min_days": 14}]}
        _, ev = watch.evaluate_checks(
            cfg,
            {},
            runners={
                "http": lambda _: (True, "ok"),
                "disk": lambda _: (True, "ok"),
                "memory": lambda _: (True, "ok"),
                "ssl": lambda _: (False, "5.2 days left (limit 14d)"),
            },
        )
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]["from"], "unknown")
        self.assertEqual(ev[0]["to"], "alert")

    def test_log_info_uses_canonical_silent_log_api(self) -> None:
        self.assertTrue(hasattr(watch, "silent_log"))
        self.assertTrue(hasattr(watch.silent_log, "log"))
        with mock.patch.object(watch.silent_log, "log") as log:
            watch.log_info("probe")
        log.assert_called_once_with("info", "probe")

    def test_format_discord_message(self) -> None:
        msg = watch.format_discord_message(
            "silent-oracle-1",
            [{"kind": "http", "name": "api", "from": "ok", "to": "alert", "detail": "HTTP 502"}],
        )
        self.assertIn("[ALERT] http:api", msg)
        self.assertIn("silent-oracle-1", msg)


if __name__ == "__main__":
    unittest.main()
