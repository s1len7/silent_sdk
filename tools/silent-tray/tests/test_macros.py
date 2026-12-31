import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

TRAY_DIR = Path(__file__).resolve().parent.parent
if str(TRAY_DIR) not in sys.path:
    sys.path.insert(0, str(TRAY_DIR))

import macros  # noqa: E402


class MacrosTests(unittest.TestCase):
    def test_example_config_is_valid(self):
        loaded = macros.load_macros(TRAY_DIR / "macros.example.json")
        self.assertIn("example-site-login", loaded)
        self.assertIn("example-env-login", loaded)

    def test_missing_config_raises(self):
        with self.assertRaises(macros.MacroError):
            macros.load_macros(TRAY_DIR / "does-not-exist.json")

    def test_dry_run_masks_secret_and_does_not_resolve(self):
        spec = {
            "demo": {
                "steps": [
                    {"type": "text", "value": "alice@example.com"},
                    {"type": "key", "key": "tab"},
                    {"type": "secret", "ref": "env:SHOULD_NOT_BE_READ"},
                    {"type": "key", "key": "enter"},
                ]
            }
        }
        called = []
        trace = macros.run_macro(
            "demo",
            spec,
            apply=False,
            secret_resolver=lambda ref: called.append(ref) or "super-secret",
        )
        self.assertEqual(called, [])
        self.assertEqual(trace[2]["value"], "***")
        self.assertFalse(trace[2]["applied"])
        self.assertNotIn("super-secret", json.dumps(trace))

    def test_apply_executes_sequence_and_masks_trace(self):
        spec = {
            "login": {
                "steps": [
                    {"type": "text", "value": "bob@example.com"},
                    {"type": "key", "key": "tab"},
                    {"type": "sleep", "ms": 50},
                    {"type": "secret", "ref": "env:TEST_PW"},
                    {"type": "key", "key": "enter"},
                ]
            }
        }
        events = []
        trace = macros.run_macro(
            "login",
            spec,
            apply=True,
            sender_text=lambda s: events.append(("text", s)),
            sender_key=lambda k: events.append(("key", k)),
            sleeper=lambda s: events.append(("sleep", s)),
            secret_resolver=lambda ref: "s3cr3t!" if ref == "env:TEST_PW" else "",
        )
        self.assertEqual(
            events,
            [
                ("text", "bob@example.com"),
                ("key", "tab"),
                ("sleep", 0.05),
                ("text", "s3cr3t!"),
                ("key", "enter"),
            ],
        )
        self.assertEqual(trace[3]["value"], "***")
        self.assertEqual(trace[3]["length"], 7)
        self.assertNotIn("s3cr3t!", json.dumps(trace))

    def test_delay_sec_rejects_out_of_range(self):
        spec = {"demo": {"steps": [{"type": "text", "value": "hi"}]}}
        for bad in (-0.1, -1, 60.1, 61):
            with self.subTest(delay_sec=bad):
                with self.assertRaises(macros.MacroError):
                    macros.run_macro("demo", spec, apply=False, delay_sec=bad)
                with self.assertRaises(macros.MacroError):
                    macros.run_macro("demo", spec, apply=True, delay_sec=bad)
        for bad_type in (True, "5", None):
            with self.subTest(delay_sec=bad_type):
                with self.assertRaises(macros.MacroError):
                    macros.run_macro("demo", spec, delay_sec=bad_type)

    def test_delay_sec_boundaries_accepted(self):
        spec = {"demo": {"steps": [{"type": "text", "value": "hi"}]}}
        slept = []
        macros.run_macro(
            "demo",
            spec,
            apply=True,
            delay_sec=60,
            sender_text=lambda s: None,
            sender_key=lambda k: None,
            sleeper=slept.append,
        )
        self.assertEqual(slept, [60.0])

    def test_delay_sec_dry_run_does_not_sleep_and_shows_in_trace(self):
        spec = {"demo": {"steps": [{"type": "text", "value": "hi"}]}}
        slept = []
        trace = macros.run_macro(
            "demo",
            spec,
            apply=False,
            delay_sec=2.5,
            sleeper=slept.append,
            sender_text=lambda s: self.fail("sender must not run in dry-run"),
            sender_key=lambda k: self.fail("sender must not run in dry-run"),
        )
        self.assertEqual(slept, [])
        self.assertEqual(
            trace[0],
            {"index": -1, "type": "delay", "delay_sec": 2.5, "applied": False},
        )
        self.assertEqual(trace[1]["index"], 0)
        self.assertEqual(trace[1]["type"], "text")

    def test_delay_sec_applies_before_first_step(self):
        spec = {
            "demo": {
                "steps": [
                    {"type": "text", "value": "hi"},
                    {"type": "key", "key": "tab"},
                ]
            }
        }
        events = []
        trace = macros.run_macro(
            "demo",
            spec,
            apply=True,
            delay_sec=1.5,
            sleeper=lambda s: events.append(("sleep", s)),
            sender_text=lambda s: events.append(("text", s)),
            sender_key=lambda k: events.append(("key", k)),
        )
        self.assertEqual(
            events,
            [("sleep", 1.5), ("text", "hi"), ("key", "tab")],
        )
        self.assertEqual(
            trace[0],
            {"index": -1, "type": "delay", "delay_sec": 1.5, "applied": True},
        )

    def test_delay_sec_zero_does_not_sleep(self):
        spec = {"demo": {"steps": [{"type": "text", "value": "hi"}]}}
        slept = []
        trace = macros.run_macro(
            "demo",
            spec,
            apply=True,
            sender_text=lambda s: None,
            sender_key=lambda k: None,
            sleeper=slept.append,
        )
        self.assertEqual(slept, [])
        self.assertEqual(len(trace), 1)
        self.assertEqual(trace[0]["type"], "text")

    def test_resolve_env_secret(self):
        val = macros.resolve_secret("env:MY_TOKEN", environ={"MY_TOKEN": "tok-123"})
        self.assertEqual(val, "tok-123")
        with self.assertRaises(macros.MacroError):
            macros.resolve_secret("env:MISSING", environ={})

    def test_invalid_secret_ref_and_steps_rejected(self):
        for bad_ref in ["plain:abc", "env:", "env:../bad", "notaref"]:
            with self.assertRaises(macros.MacroError):
                macros.validate_macro("bad", {"steps": [{"type": "secret", "ref": bad_ref}]})
        with self.assertRaises(macros.MacroError):
            macros.validate_macro("bad", {"steps": [{"type": "unknown"}]})
        with self.assertRaises(macros.MacroError):
            macros.validate_macro("bad", {"steps": [{"type": "key", "key": "f99"}]})
        with self.assertRaises(macros.MacroError):
            macros.validate_macro("bad", {"steps": [{"type": "sleep", "ms": -1}]})

    def test_dpapi_fails_loudly_on_non_windows(self):
        if sys.platform != "win32":
            with self.assertRaises(macros.MacroError):
                macros.resolve_secret("dpapi:EXAMPLE_PW")

    def test_cli_list_validate_and_dry_run_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "macros.json"
            cfg.write_text(
                json.dumps(
                    {
                        "macros": {
                            "m1": {
                                "description": "demo",
                                "steps": [{"type": "text", "value": "hi"}],
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            rc = macros.main(["--config", str(cfg), "--json", "validate"])
            self.assertEqual(rc, 0)
            rc = macros.main(["--config", str(cfg), "--json", "run", "m1"])
            self.assertEqual(rc, 0)

    def test_cli_delay_sec_dry_run_reports_without_waiting(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "macros.json"
            cfg.write_text(
                json.dumps(
                    {
                        "macros": {
                            "m1": {
                                "description": "demo",
                                "steps": [{"type": "text", "value": "hi"}],
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = macros.main(
                    ["--config", str(cfg), "--json", "run", "m1", "--delay-sec", "2.5"]
                )
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["delay_sec"], 2.5)
            self.assertEqual(
                payload["trace"][0],
                {"index": -1, "type": "delay", "delay_sec": 2.5, "applied": False},
            )
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = macros.main(["--config", str(cfg), "run", "m1", "--delay-sec", "61"])
            self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
