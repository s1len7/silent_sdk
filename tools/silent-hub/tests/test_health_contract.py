"""health_contract 기준 5필드 계약 단위 테스트 (stdlib 전용)."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import health_contract  # noqa: E402


class HealthContractTest(unittest.TestCase):
    def test_build_health_emits_five_baseline_fields(self):
        payload = health_contract.build_health(
            "demo", version="1.2.3", started_at=100.0, extra={"model": "x"}
        )
        self.assertEqual(payload["ok"], True)
        self.assertEqual(payload["service"], "demo")
        self.assertEqual(payload["version"], "1.2.3")
        self.assertEqual(payload["degraded"], [])
        self.assertEqual(payload["model"], "x")
        self.assertEqual(health_contract.validate_health_payload(payload), [])

    def test_uptime_seconds_is_non_negative_integer(self):
        self.assertEqual(health_contract.uptime_seconds(100.0, now=112.9), 12)
        self.assertEqual(health_contract.uptime_seconds(100.0, now=99.0), 0)

    def test_degraded_is_list_of_strings(self):
        payload = health_contract.build_health(
            "demo", degraded=["relay"], extra={"degraded": "override-attempt"}
        )
        self.assertEqual(payload["degraded"], ["relay"])
        self.assertEqual(health_contract.validate_health_payload(payload), [])

    def test_extra_cannot_override_baseline_fields(self):
        payload = health_contract.build_health(
            "demo", version="1.0.0", ok=False, extra={"ok": True, "service": "other", "uptime_s": 99}
        )
        self.assertIs(payload["ok"], False)
        self.assertEqual(payload["service"], "demo")
        self.assertEqual(payload["uptime_s"], 0)

    def test_validate_reports_missing_and_bad_types(self):
        errors = health_contract.validate_health_payload(
            {"ok": "yes", "service": "", "uptime_s": -1, "degraded": "none"}
        )
        joined = "\n".join(errors)
        self.assertIn("missing baseline field: version", joined)
        self.assertIn("ok must be a boolean", joined)
        self.assertIn("service must be a non-empty string", joined)
        self.assertIn("uptime_s must be a non-negative integer", joined)
        self.assertIn("degraded must be an array of strings", joined)

    def test_validate_rejects_non_object(self):
        self.assertEqual(
            health_contract.validate_health_payload([]),
            ["payload must be a JSON object"],
        )


if __name__ == "__main__":
    unittest.main()
