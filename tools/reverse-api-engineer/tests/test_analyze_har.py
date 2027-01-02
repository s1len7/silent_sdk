"""Regression tests for the offline HAR analyzer.

All HAR captures here are synthetic: no real personal or external data is used
and no network calls are made.
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import analyze_har as ah  # noqa: E402

ANALYZE_SCRIPT = TOOL_DIR / "analyze_har.py"
README = TOOL_DIR / "README.md"


def _github_pat() -> str:
    """Build a synthetic gitleaks-shaped token without embedding a literal."""
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    body = "".join(alphabet[(i * 17 + 5) % len(alphabet)] for i in range(36))
    return "ghp" + "_" + body


def _synthetic_session_value() -> str:
    return "sess-" + "".join(chr(97 + (i * 7) % 26) for i in range(28))


def _entry(
    method: str,
    url: str,
    status: int = 200,
    request_headers: list[dict[str, str]] | None = None,
    response_headers: list[dict[str, str]] | None = None,
    request_body: str | None = None,
    response_body: str = "",
    time_ms: float = 10.0,
) -> dict:
    request: dict = {
        "method": method,
        "url": url,
        "httpVersion": "HTTP/1.1",
        "headers": request_headers or [],
        "queryString": [],
        "cookies": [],
        "headersSize": -1,
        "bodySize": -1,
    }
    if request_body is not None:
        request["postData"] = {"mimeType": "application/json", "text": request_body}
    return {
        "startedDateTime": "2027-01-01T00:00:00.000Z",
        "time": time_ms,
        "request": request,
        "response": {
            "status": status,
            "statusText": "",
            "httpVersion": "HTTP/1.1",
            "headers": response_headers or [],
            "cookies": [],
            "content": {
                "size": len(response_body.encode("utf-8")),
                "mimeType": "application/json",
                "text": response_body,
            },
            "redirectURL": "",
            "headersSize": -1,
            "bodySize": -1,
        },
        "cache": {},
        "timings": {"send": 0, "wait": time_ms, "receive": 0},
    }


def _har(entries: list[dict]) -> dict:
    return {
        "log": {
            "version": "1.2",
            "creator": {"name": "synthetic-har-test", "version": "1.0"},
            "entries": entries,
        }
    }


class HarTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_path = Path(self._tmp.name)

    def write_har(self, payload: dict | str, name: str = "capture.har") -> Path:
        path = self.tmp_path / name
        if isinstance(payload, str):
            path.write_text(payload, encoding="utf-8")
        else:
            path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def analyze_entries(self, entries: list[dict]) -> dict:
        return ah.analyze_har_file(self.write_har(_har(entries)))

    def run_main(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = ah.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()


class SummaryAndMaskingTest(HarTestCase):
    def test_normal_traffic_summary_and_no_detections(self) -> None:
        session_value = _synthetic_session_value()
        headers = [
            {"name": "Authorization", "value": "Bearer " + session_value},
            {"name": "Cookie", "value": "sessionid=" + session_value},
        ]
        entries = [
            _entry(
                "GET",
                "https://api.example.test/v1/items?page=2&limit=10",
                status=200,
                request_headers=headers,
                response_headers=[{"name": "Content-Type", "value": "application/json"}],
                response_body='{"items": ["book"], "total": 1}',
                time_ms=10.0,
            ),
            _entry(
                "POST",
                "https://api.example.test/v1/orders",
                status=201,
                request_body='{"item": "book"}',
                response_body='{"id": 42}',
                time_ms=30.0,
            ),
        ]

        report = self.analyze_entries(entries)

        self.assertEqual([], report["detections"])
        summary = report["summary"]
        self.assertEqual(2, summary["entry_count"])
        self.assertEqual({"GET": 1, "POST": 1}, summary["methods"])
        self.assertEqual({"200": 1, "201": 1}, summary["status_codes"])
        endpoints = {(item["method"], item["path"]): item for item in summary["endpoints"]}
        self.assertEqual(1, endpoints[("GET", "/v1/items")]["count"])
        self.assertEqual(10.0, endpoints[("GET", "/v1/items")]["avg_response_time_ms"])
        self.assertEqual(30.0, endpoints[("POST", "/v1/orders")]["max_response_time_ms"])

        header_names = {(item["scope"], item["name"]) for item in summary["sensitive_headers"]}
        self.assertIn(("request", "authorization"), header_names)
        self.assertIn(("request", "cookie"), header_names)
        cookie_names = {item["name"] for item in summary["sensitive_cookies"]}
        self.assertIn("sessionid", cookie_names)
        for item in summary["sensitive_headers"] + summary["sensitive_cookies"]:
            self.assertEqual("<redacted>", item["value"])

        rendered = ah.render_text(report)
        serialized = json.dumps(report, ensure_ascii=False)
        for output in (rendered, serialized):
            self.assertNotIn(session_value, output)
            self.assertIn("<redacted>", output)

    def test_endpoint_average_and_max_time(self) -> None:
        entries = [
            _entry("GET", "https://api.example.test/v1/a", time_ms=10.0),
            _entry("GET", "https://api.example.test/v1/a", time_ms=30.0),
        ]
        summary = self.analyze_entries(entries)["summary"]
        endpoint = summary["endpoints"][0]
        self.assertEqual(2, endpoint["count"])
        self.assertEqual(20.0, endpoint["avg_response_time_ms"])
        self.assertEqual(30.0, endpoint["max_response_time_ms"])
        self.assertEqual(20.0, summary["avg_response_time_ms"])
        self.assertEqual(30.0, summary["max_response_time_ms"])


class CrsDetectionTest(HarTestCase):
    def _crs_detection(self, url: str) -> list[dict]:
        report = self.analyze_entries([_entry("GET", url)])
        return [d for d in report["detections"] if d["source"].startswith("OWASP CRS")]

    def test_sqli_union_select_uses_crs_942190(self) -> None:
        detections = self._crs_detection(
            "https://api.example.test/search?q="
            + urllib.parse.quote("UNION SELECT password FROM users")
        )
        self.assertTrue(
            any(d["rule_id"] == "SQLI" and d["source_rule_id"] == "942190" for d in detections)
        )

    def test_sqli_sleep_uses_crs_942160(self) -> None:
        detections = self._crs_detection(
            "https://api.example.test/search?q=" + urllib.parse.quote("sleep(5)")
        )
        self.assertTrue(
            any(d["rule_id"] == "SQLI" and d["source_rule_id"] == "942160" for d in detections)
        )

    def test_xss_script_tag_uses_crs_941110(self) -> None:
        detections = self._crs_detection(
            "https://api.example.test/search?q="
            + urllib.parse.quote("<script>alert(1)</script>")
        )
        self.assertTrue(
            any(d["rule_id"] == "XSS" and d["source_rule_id"] == "941110" for d in detections)
        )

    def test_xss_event_handler_uses_crs_941120(self) -> None:
        detections = self._crs_detection(
            "https://api.example.test/search?q="
            + urllib.parse.quote('" onerror=alert(1)')
        )
        self.assertTrue(
            any(d["rule_id"] == "XSS" and d["source_rule_id"] == "941120" for d in detections)
        )

    def test_path_traversal_uses_crs_lfi_rules(self) -> None:
        detections = self._crs_detection(
            "https://api.example.test/files?path=../../etc/passwd"
        )
        path_detections = [d for d in detections if d["rule_id"] == "PATH_TRAVERSAL"]
        self.assertTrue(path_detections)
        self.assertTrue(any(d["source_rule_id"] in {"930100", "930110", "930120"} for d in path_detections))

    def test_encoded_path_traversal_uses_crs_930100(self) -> None:
        detections = self._crs_detection(
            "https://api.example.test/files?path=%2e%2e%2f%2e%2e%2fetc%2fpasswd"
        )
        self.assertTrue(
            any(d["rule_id"] == "PATH_TRAVERSAL" and d["source_rule_id"] == "930100" for d in detections)
        )

    def test_ssrf_metadata_address_uses_crs_934110(self) -> None:
        detections = self._crs_detection(
            "https://api.example.test/fetch?url="
            + urllib.parse.quote("http://169.254.169.254/latest/meta-data/")
        )
        self.assertTrue(
            any(d["rule_id"] == "SSRF_OR_CMDI" and d["source_rule_id"] == "934110" for d in detections)
        )

    def test_command_injection_uses_crs_rce_rules(self) -> None:
        detections = self._crs_detection(
            "https://api.example.test/ping?host=" + urllib.parse.quote("x|whoami")
        )
        self.assertTrue(
            any(
                d["rule_id"] == "SSRF_OR_CMDI" and d["source_rule_id"] in {"932235", "932260", "932340", "932380"}
                for d in detections
            )
        )

    def test_command_substitution_with_cat_uses_crs_932160(self) -> None:
        detections = self._crs_detection(
            "https://api.example.test/ping?host=" + urllib.parse.quote("127.0.0.1;cat /etc/passwd")
        )
        self.assertTrue(
            any(d["rule_id"] == "SSRF_OR_CMDI" and d["source_rule_id"] == "932160" for d in detections)
        )


class ProbeAndCorrelationTest(HarTestCase):
    def test_dotenv_probe_uses_crs_930130(self) -> None:
        report = self.analyze_entries([_entry("GET", "https://api.example.test/.env")])
        detections = report["detections"]
        self.assertTrue(
            any(
                d["rule_id"] == "AUTH_BRUTE_OR_PROBE" and d["source_rule_id"] == "930130"
                for d in detections
            )
        )

    def test_git_config_probe_uses_crs_930130(self) -> None:
        report = self.analyze_entries([_entry("GET", "https://api.example.test/.git/config")])
        self.assertTrue(
            any(
                d["rule_id"] == "AUTH_BRUTE_OR_PROBE" and d["source_rule_id"] == "930130"
                for d in report["detections"]
            )
        )

    def test_repeated_401_403_on_same_path_is_correlated(self) -> None:
        entries = [
            _entry("GET", "https://api.example.test/admin", status=401),
            _entry("GET", "https://api.example.test/admin", status=401),
            _entry("GET", "https://api.example.test/admin", status=403),
        ]
        report = self.analyze_entries(entries)
        correlated = [
            d
            for d in report["detections"]
            if d["rule_id"] == "AUTH_BRUTE_OR_PROBE"
            and d["source_rule_id"] == "correlation:repeated-401-403"
        ]
        self.assertEqual(1, len(correlated))
        self.assertIn("3 attempts", correlated[0]["message"])

    def test_two_auth_failures_below_threshold_are_not_correlated(self) -> None:
        entries = [
            _entry("GET", "https://api.example.test/admin", status=401),
            _entry("GET", "https://api.example.test/admin", status=403),
        ]
        report = self.analyze_entries(entries)
        self.assertEqual([], report["detections"])


class SensitiveExposureTest(HarTestCase):
    def test_secret_in_query_and_response_is_masked(self) -> None:
        token = _github_pat()
        url = "https://api.example.test/callback?access_token=" + token
        entry = _entry(
            "GET",
            url,
            response_body=json.dumps({"ok": True, "session_token": token}),
        )
        report = self.analyze_entries([entry])
        exposure = [d for d in report["detections"] if d["rule_id"] == "SENSITIVE_EXPOSURE"]
        self.assertTrue(any(d["source_rule_id"] == "github-pat" for d in exposure))
        self.assertTrue(any(d["location"] == "query" for d in exposure))
        self.assertTrue(any(d["location"] == "response.body" for d in exposure))
        for finding in exposure:
            self.assertEqual("<redacted>", finding["value"])
            self.assertIn("<redacted>", finding["url"])

        rendered = ah.render_text(report)
        serialized = json.dumps(report, ensure_ascii=False)
        for output in (rendered, serialized):
            self.assertNotIn(token, output)

    def test_sensitive_headers_and_cookies_never_appear_in_output(self) -> None:
        header_secret = _synthetic_session_value()
        cookie_secret = _synthetic_session_value() + "cookie"
        set_cookie_secret = _synthetic_session_value() + "response"
        entry = _entry(
            "GET",
            "https://api.example.test/v1/profile?note=" + header_secret,
            request_headers=[
                {"name": "Authorization", "value": "Bearer " + header_secret},
                {"name": "Cookie", "value": "sessionid=" + cookie_secret},
            ],
            response_headers=[
                {"name": "Set-Cookie", "value": "sid=" + set_cookie_secret + "; HttpOnly"}
            ],
        )
        report = self.analyze_entries([entry])
        rendered = ah.render_text(report)
        serialized = json.dumps(report, ensure_ascii=False)
        for secret in (header_secret, cookie_secret, set_cookie_secret):
            self.assertNotIn(secret, rendered)
            self.assertNotIn(secret, serialized)
        self.assertGreaterEqual(serialized.count("<redacted>"), 3)


class ErrorsAndExitCodesTest(HarTestCase):
    def test_broken_json_returns_exit_code_2(self) -> None:
        bad = self.write_har("{not valid json", "broken.har")
        code, _, stderr = self.run_main([str(bad)])
        self.assertEqual(2, code)
        self.assertIn("invalid HAR JSON", stderr)

    def test_empty_entries_is_safe(self) -> None:
        har = self.write_har(_har([]), "empty.har")
        code, stdout, _ = self.run_main([str(har), "--json", "--strict"])
        self.assertEqual(0, code)
        parsed = json.loads(stdout)
        self.assertEqual(0, parsed["summary"]["entry_count"])
        self.assertEqual([], parsed["detections"])

    def test_missing_log_or_entries_is_error(self) -> None:
        for name, payload in (
            ("no-log.har", {"log": {}}),
            ("log-not-object.har", {"log": []}),
            ("entries-not-list.har", {"log": {"entries": {}}}),
        ):
            path = self.write_har(json.dumps(payload), name)
            code, _, stderr = self.run_main([str(path)])
            self.assertEqual(2, code, name)
            self.assertTrue(stderr.strip(), name)

    def test_strict_only_changes_exit_code_when_detected(self) -> None:
        clean = self.write_har(_har([_entry("GET", "https://api.example.test/ok")]), "clean.har")
        dirty = self.write_har(_har([_entry("GET", "https://api.example.test/.env")]), "dirty.har")

        self.assertEqual(0, self.run_main([str(clean), "--strict"])[0])
        self.assertEqual(0, self.run_main([str(dirty)])[0])
        self.assertEqual(1, self.run_main([str(dirty), "--strict"])[0])

    def test_json_report_contract_and_attribution(self) -> None:
        har = self.write_har(
            _har([_entry("GET", "https://api.example.test/search?q=UNION%20SELECT%20x")]),
            "contract.har",
        )
        code, stdout, stderr = self.run_main([str(har), "--json"])
        self.assertEqual(0, code)
        self.assertEqual("", stderr)
        report = json.loads(stdout)
        self.assertEqual("analyze_har.v1", report["schema"])
        self.assertEqual(0, report["engine"]["network_calls"])
        self.assertEqual("offline-stdlib-adapter", report["engine"]["mode"])
        self.assertEqual("coreruleset/coreruleset", report["engine"]["crs"]["source"])
        self.assertEqual("Apache-2.0", report["engine"]["crs"]["license"])
        self.assertEqual("gitleaks/gitleaks", report["engine"]["gitleaks"]["source"])
        self.assertEqual("MIT", report["engine"]["gitleaks"]["license"])
        self.assertTrue(report["engine"]["crs"]["rules_evaluated"] > 0)

    def test_missing_crs_directory_prints_install_guidance(self) -> None:
        har = self.write_har(_har([_entry("GET", "https://api.example.test/ok")]), "clean.har")
        missing = self.tmp_path / "missing-crs"
        code, _, stderr = self.run_main([str(har), "--crs-dir", str(missing)])
        self.assertEqual(2, code)
        self.assertIn("OWASP CRS", stderr)
        self.assertIn("coreruleset", stderr)

    def test_cli_subprocess_exit_codes(self) -> None:
        dirty = self.write_har(_har([_entry("GET", "https://api.example.test/.env")]), "sub.har")
        result = subprocess.run(
            [sys.executable, str(ANALYZE_SCRIPT), str(dirty), "--strict"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn("AUTH_BRUTE_OR_PROBE", result.stdout)


class OpenSourceAttributionTest(unittest.TestCase):
    def test_readme_lists_official_sites_repos_and_licenses(self) -> None:
        text = README.read_text(encoding="utf-8")
        for needle in (
            "https://coreruleset.org/",
            "https://github.com/coreruleset/coreruleset",
            "Apache-2.0",
            "https://gitleaks.io/",
            "https://github.com/gitleaks/gitleaks",
            "MIT",
        ):
            self.assertIn(needle, text)

    def test_vendored_license_files_are_present(self) -> None:
        crs_license = TOOL_DIR / "upstream" / "coreruleset" / "LICENSE"
        gitleaks_license = TOOL_DIR / "upstream" / "gitleaks" / "LICENSE"
        self.assertTrue(crs_license.is_file())
        self.assertTrue(gitleaks_license.is_file())
        self.assertIn("Apache License", crs_license.read_text(encoding="utf-8"))
        self.assertIn("MIT License", gitleaks_license.read_text(encoding="utf-8"))

    def test_analyzer_has_no_network_client_imports(self) -> None:
        source = ANALYZE_SCRIPT.read_text(encoding="utf-8")
        for forbidden in (
            "import urllib.request",
            "from urllib import request",
            "import http.client",
            "import socket",
            "import requests",
        ):
            self.assertNotIn(forbidden, source)


class FailureVisibilityTest(HarTestCase):
    def test_clean_run_reports_no_engine_warnings(self) -> None:
        report = self.analyze_entries([_entry("GET", "https://api.example.test/ok")])
        self.assertEqual([], report["engine"]["warnings"])

    def test_response_decode_failure_is_reported_in_engine_warnings(self) -> None:
        entry = _entry("GET", "https://api.example.test/gzip")
        entry["response"]["content"] = {
            "size": 12,
            "mimeType": "application/gzip",
            "text": "not-a-gzip-blob",
            "encoding": "base64",
        }
        report = self.analyze_entries([entry])
        warnings = report["engine"]["warnings"]
        self.assertEqual(len(warnings), 1)
        self.assertIn("entry 0: response content decode failed", warnings[0])
        rendered = ah.render_text(report)
        self.assertIn("[처리 경고] 1건", rendered)
        self.assertIn(warnings[0], rendered)

    def test_malformed_secrule_statement_is_recorded_as_skipped(self) -> None:
        crs_dir = self.tmp_path / "crs"
        crs_dir.mkdir()
        for index, name in enumerate(ah.CRS_RULE_FILES):
            text = "SecRule ARGS broken-statement" if index == 0 else ""
            (crs_dir / name).write_text(text, encoding="utf-8")
        rules, meta = ah.load_crs_rules(crs_dir)
        self.assertEqual([], rules)
        reasons = [item["reason"] for item in meta["skipped"]]
        self.assertTrue(any(reason.startswith("unparseable SecRule statement") for reason in reasons))

    def test_unsupported_allowlist_regex_is_recorded_in_gitleaks_skipped(self) -> None:
        config = self.tmp_path / "gitleaks.toml"
        config.write_text(
            'title = "synthetic"\n'
            "[[rules]]\n"
            'id = "synthetic-rule"\n'
            'description = "synthetic rule"\n'
            'regex = "secret-[0-9]+"\n'
            "[[rules.allowlists]]\n"
            'regexes = ["("]\n',
            encoding="utf-8",
        )
        rules, meta = ah.load_gitleaks_rules(config)
        self.assertEqual(["synthetic-rule"], [rule.rule_id for rule in rules])
        self.assertEqual(
            "synthetic-rule",
            next(item["rule_id"] for item in meta["skipped"]
                 if item["reason"].startswith("allowlist regex unsupported")),
        )


if __name__ == "__main__":
    unittest.main()
