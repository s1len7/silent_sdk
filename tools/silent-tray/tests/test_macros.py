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


if __name__ == "__main__":
    unittest.main()
