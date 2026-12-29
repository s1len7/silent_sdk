"""Unit tests for tools/silent-tray/pickle-remote-bridge/set_config_value.py."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "set_config_value.py"
SPEC = importlib.util.spec_from_file_location("set_config_value", MODULE_PATH)
assert SPEC and SPEC.loader
mod = importlib.util.module_from_spec(SPEC)
sys.modules["set_config_value"] = mod
SPEC.loader.exec_module(mod)


class SetConfigValueTests(unittest.TestCase):
    def test_validate_rel_path_accepts_tools_config(self) -> None:
        p = mod.validate_rel_path("tools/cron-watch/config.json")
        self.assertTrue(p.as_posix().endswith("tools/cron-watch/config.json"))

    def test_validate_rel_path_rejects_traversal_and_example(self) -> None:
        for bad in (
            "../secret/config.json",
            "tools/../AGENTS.md",
            "tools/cron-watch/config.example.json",
            "/etc/config.json",
        ):
            with self.assertRaises(ValueError):
                mod.validate_rel_path(bad)

    def test_validate_key_path_blocks_secrets(self) -> None:
        self.assertEqual(mod.validate_key_path("discord.channel_id"), ["discord", "channel_id"])
        for bad in ("token", "discord.token_env", "api_key", "user.password", "client_secret", "auth"):
            with self.assertRaises(ValueError):
                mod.validate_key_path(bad)

    def test_parse_value_and_set_nested(self) -> None:
        data: dict = {"discord": {"enabled": False}}
        mod.set_nested_value(data, ["discord", "enabled"], mod.parse_value("true"))
        mod.set_nested_value(data, ["http_checks", "limit"], mod.parse_value("10"))
        mod.set_nested_value(data, ["host_label"], mod.parse_value("node-1"))
        self.assertIs(data["discord"]["enabled"], True)
        self.assertEqual(data["http_checks"]["limit"], 10)
        self.assertEqual(data["host_label"], "node-1")


if __name__ == "__main__":
    unittest.main()
