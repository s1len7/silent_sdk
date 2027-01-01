"""agent-bridge 기본 포트와 remote-mcp 바인딩 표기가 실제 설정과 맞는지 검증한다."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
AGENT_BRIDGE = ROOT / "tools" / "silent-hub" / "agent-bridge"
REMOTE_MCP = ROOT / "tools" / "silent-hub" / "remote-mcp"


class AgentBridgePortDefaultsTest(unittest.TestCase):
    def test_example_config_uses_desktop_default_port(self):
        config = json.loads((AGENT_BRIDGE / "config.example.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(config["host"], "127.0.0.1")
        self.assertEqual(config["port"], 14674)

    def test_slack_bridge_fallback_relay_url_matches_default_port(self):
        source = (AGENT_BRIDGE / "slack" / "bridge.mjs").read_text(encoding="utf-8")
        self.assertIn('relayUrl = "http://127.0.0.1:14674"', source)
        self.assertNotIn("127.0.0.1:8787", source)

    def test_remote_mcp_example_relay_health_uses_agent_bridge_port(self):
        example = json.loads((REMOTE_MCP / "config.example.json").read_text(encoding="utf-8-sig"))
        agent_bridge = json.loads((AGENT_BRIDGE / "config.example.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(example["host"], "127.0.0.1")
        self.assertEqual(example["port"], 8790)
        health_cmd = example["actions"]["relay-health"]["cmd"]
        self.assertTrue(
            any(f"127.0.0.1:{agent_bridge['port']}/health" in part for part in health_cmd),
            health_cmd,
        )
        self.assertFalse(any(":8787" in part for part in health_cmd), health_cmd)


class RemoteMcpBindingDocumentationTest(unittest.TestCase):
    def test_tracked_config_binding_is_explained_in_readme(self):
        config = json.loads((REMOTE_MCP / "config.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(config["port"], 8790)
        if config["host"] != "0.0.0.0":
            self.skipTest("tracked config.json is no longer bound to 0.0.0.0")
        readme = (REMOTE_MCP / "README.md").read_text(encoding="utf-8")
        self.assertIn("`0.0.0.0`", readme)
        self.assertRegex(readme, re.compile(r"config\.json.{0,80}0\.0\.0\.0|0\.0\.0\.0.{0,80}config\.json"))
        self.assertIn("127.0.0.1", readme)

    def test_ports_registry_documents_tracked_binding(self):
        text = (ROOT / "config" / "ports.md").read_text(encoding="utf-8")
        row = next(line for line in text.splitlines() if line.startswith("| 8790 |"))
        self.assertIn("0.0.0.0", row)
        self.assertIn("127.0.0.1", row)
        self.assertNotIn("8787", text)


if __name__ == "__main__":
    unittest.main()
