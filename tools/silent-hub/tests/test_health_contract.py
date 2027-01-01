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

    def test_baseline_fields_tuple_is_the_contract(self):
        self.assertEqual(health_contract.BASELINE_FIELDS,
                         ("ok", "service", "version", "uptime_s", "degraded"))

    def test_build_health_defaults_and_coercions(self):
        payload = health_contract.build_health("svc")
        self.assertEqual(payload, {
            "ok": True, "service": "svc", "version": "unknown",
            "uptime_s": 0, "degraded": [],
        })
        payload = health_contract.build_health(
            "svc", version="", degraded=("relay", 2), started_at=100.0)
        self.assertEqual(payload["version"], "unknown")
        self.assertEqual(payload["degraded"], ["relay", "2"])
        self.assertIsInstance(payload["uptime_s"], int)
        self.assertGreaterEqual(payload["uptime_s"], 0)

    def test_build_health_does_not_mutate_extra(self):
        extra = {"actions": ["a"], "mcp": True}
        payload = health_contract.build_health("svc", extra=extra)
        self.assertEqual(extra, {"actions": ["a"], "mcp": True})
        self.assertEqual(payload["actions"], ["a"])
        self.assertIs(payload["mcp"], True)

    def test_validate_reports_every_missing_field_on_empty_object(self):
        errors = health_contract.validate_health_payload({})
        self.assertEqual(errors, [
            "missing baseline field: ok",
            "missing baseline field: service",
            "missing baseline field: version",
            "missing baseline field: uptime_s",
            "missing baseline field: degraded",
        ])

    def test_validate_type_edges(self):
        base = {"ok": True, "service": "svc", "version": "1", "uptime_s": 0,
                "degraded": []}
        self.assertEqual(health_contract.validate_health_payload(base), [])
        for field, value, expected in (
            ("ok", 1, "ok must be a boolean"),
            ("ok", "true", "ok must be a boolean"),
            ("service", 5, "service must be a non-empty string"),
            ("service", "   ", "service must be a non-empty string"),
            ("version", None, "version must be a non-empty string"),
            ("version", " ", "version must be a non-empty string"),
            ("uptime_s", True, "uptime_s must be a non-negative integer"),
            ("uptime_s", 1.5, "uptime_s must be a non-negative integer"),
            ("degraded", ("relay",), "degraded must be an array of strings"),
            ("degraded", [1], "degraded must be an array of strings"),
        ):
            with self.subTest(field=field, value=value):
                errors = health_contract.validate_health_payload(dict(base, **{field: value}))
                self.assertIn(expected, errors)
        for bad in (None, "svc", 5):
            self.assertEqual(health_contract.validate_health_payload(bad),
                             ["payload must be a JSON object"])


if __name__ == "__main__":
    unittest.main()
