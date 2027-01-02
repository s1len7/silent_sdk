import contextlib
import datetime as dt
import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import check_a1_capacity as app


class ApiError(Exception):
    def __init__(self, status):
        self.status = status


class FakeApi:
    def __init__(self, statuses=(), existing=False):
        self.statuses = list(statuses)
        self.existing = existing

    def existing_a1(self, config):
        return self.existing

    def capacity(self, config):
        result = self.statuses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result, None


class CapacityAlertTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state_path = pathlib.Path(self.temp.name) / "state.json"
        self.env = mock.patch.dict("os.environ", {"A1_STATE_FILE": str(self.state_path)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def call(self, api, notifier=None, sleep=None):
        args = mock.Mock(dry_run=False)
        config = {"region": "test-region", "availability_domain": "test-ad",
                  "compartment_id": "test-compartment"}
        with mock.patch("check_a1_capacity.settings", return_value=config):
            return app.run(args, api_factory=lambda _: api,
                           notifier=notifier or mock.Mock(), sleep=sleep or mock.Mock())

    def test_transition_alerts_and_retransition_alerts_immediately(self):
        notifier = mock.Mock()
        for status in ("UNAVAILABLE", "AVAILABLE", "UNAVAILABLE", "AVAILABLE"):
            self.call(FakeApi([status]), notifier)
        state = json.loads(self.state_path.read_text())
        self.assertEqual(state["last_status"], "AVAILABLE")
        self.assertEqual(notifier.call_count, 2)

    def test_available_cooldown_suppresses_duplicate_alert(self):
        now = dt.datetime.now(dt.timezone.utc)
        state = {**app.STATE_FIELDS, "last_status": "AVAILABLE",
                 "last_alert_ts": now.isoformat()}
        notifier = mock.Mock()
        app.process_status("AVAILABLE", 4, state, now=now, notifier=notifier)
        notifier.assert_not_called()

    def test_429_records_backoff_and_error_count(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.call(FakeApi([ApiError(429), ("UNAVAILABLE", None)]), sleep=mock.Mock())
        state = json.loads(self.state_path.read_text())
        self.assertIn("retry_in_seconds=1", output.getvalue())
        self.assertEqual(state["consecutive_errors"], 0)

    def test_401_stops_and_alerts_once(self):
        notifier = mock.Mock()
        for _ in range(2):
            self.call(FakeApi([ApiError(401)]), notifier)
        state = json.loads(self.state_path.read_text())
        self.assertEqual(state["stopped_reason"], "authorization_401")
        self.assertEqual(notifier.call_count, 1)

    def test_existing_a1_stops(self):
        notifier = mock.Mock()
        self.call(FakeApi(existing=True), notifier)
        self.assertEqual(json.loads(self.state_path.read_text())["stopped_reason"],
                         "existing_a1_instance")
        notifier.assert_called_once()

    def test_telegram_credentials_uses_shared_silent_hub_bridge(self):
        env_file = pathlib.Path(self.temp.name) / ".telegram-notify"
        env_file.write_text(
            "TELEGRAM_BOT_TOKEN=123:abc\nTELEGRAM_ALLOW_CHAT_IDS=456,789\n",
            encoding="utf-8")
        env = {"TELEGRAM_ENV_FILE": str(env_file), "TELEGRAM_BOT_TOKEN": "",
               "TELEGRAM_CHAT_ID": "", "BW_SESSION": ""}
        with mock.patch.dict("os.environ", env):
            token, chat_id = app.telegram_credentials()
        # 공용 telegram_bridge.load_config는 ALLOW_CHAT_IDS 첫 값을 chat_id로 쓴다.
        self.assertEqual((token, chat_id), ("123:abc", "456"))

    def _require_bridge_dir(self):
        bridge_dir = pathlib.Path(app.__file__).resolve().parents[4] / "tools" / "silent-hub" / "agent-bridge" / "telegram"
        if not bridge_dir.is_dir():
            self.skipTest("silent-hub telegram bridge is not present")

    def test_telegram_credentials_falls_back_to_env_file_after_bridge_error(self):
        self._require_bridge_dir()
        env_file = pathlib.Path(self.temp.name) / ".telegram-notify"
        env_file.write_text("TELEGRAM_BOT_TOKEN=123:abc\nTELEGRAM_CHAT_ID=456\n", encoding="utf-8")
        env = {"TELEGRAM_ENV_FILE": str(env_file), "TELEGRAM_BOT_TOKEN": "",
               "TELEGRAM_CHAT_ID": "", "BW_SESSION": ""}
        with mock.patch.dict("os.environ", env), \
                mock.patch.dict(sys.modules, {"telegram_bridge": None}), \
                mock.patch.object(app, "log") as log_mock:
            token, chat_id = app.telegram_credentials()
        self.assertEqual((token, chat_id), ("123:abc", "456"))
        self.assertEqual([c.args[0] for c in log_mock.call_args_list], ["warn"])

    def test_telegram_credentials_logs_warn_when_bridge_and_env_file_fail(self):
        self._require_bridge_dir()
        missing = pathlib.Path(self.temp.name) / "missing-telegram.env"
        env = {"TELEGRAM_ENV_FILE": str(missing), "TELEGRAM_BOT_TOKEN": "",
               "TELEGRAM_CHAT_ID": "", "BW_SESSION": ""}
        with mock.patch.dict("os.environ", env), \
                mock.patch.dict(sys.modules, {"telegram_bridge": None}), \
                mock.patch.object(app, "log") as log_mock:
            with self.assertRaises(RuntimeError):
                app.telegram_credentials()
        warnings = [call for call in log_mock.call_args_list if call.args[0] == "warn"]
        self.assertEqual(len(warnings), 2)
        self.assertIn("Telegram bridge credential load failed", warnings[0].args[1])
        self.assertIn(warnings[0].kwargs["error_type"], ("ImportError", "ModuleNotFoundError"))
        self.assertIn("Telegram env file read failed", warnings[1].args[1])
        self.assertEqual(warnings[1].kwargs["error_type"], "FileNotFoundError")

    def test_terminated_a1_instance_is_ignored(self):
        api = app.OciApi.__new__(app.OciApi)
        api.request = mock.Mock(return_value=([{
            "shape": "VM.Standard.A1.Flex", "lifecycleState": "TERMINATED"}], {}))
        config = {"compartment_id": "test-compartment", "availability_domain": "test-ad"}
        self.assertFalse(api.existing_a1(config))

    def test_post_signing_string_includes_target_host_and_body_headers(self):
        headers = {"date": "Tue, 23 Dec 2026 06:00:00 GMT", "host": "iaas.test.oraclecloud.com",
                   "content-length": "2", "content-type": "application/json",
                   "x-content-sha256": "digest"}
        value, names = app.signing_string("POST", "https://iaas.test.oraclecloud.com/path?a=1",
                                          headers, include_body=True)
        self.assertEqual(value, "date: Tue, 23 Dec 2026 06:00:00 GMT\n"
                         "(request-target): post /path?a=1\n"
                         "host: iaas.test.oraclecloud.com\n"
                         "content-length: 2\ncontent-type: application/json\n"
                         "x-content-sha256: digest")
        self.assertEqual(names, ["date", "(request-target)", "host", "content-length",
                                 "content-type", "x-content-sha256"])

    def test_signed_request_mocks_openssl_and_network(self):
        api = app.OciApi({"region": "test-region"})
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = b"{}"
        with mock.patch.object(api, "_openssl", return_value=b"signature") as openssl, \
                mock.patch("check_a1_capacity.urllib.request.urlopen", return_value=response) as urlopen:
            result, _ = api._signed_request(
                "POST", "https://iaas.test.oraclecloud.com/path", "session-key.pem",
                "ST$token", b"{}")
        self.assertEqual(result, {})
        openssl.assert_called_once()
        urlopen.assert_called_once()
        request = urlopen.call_args.args[0]
        self.assertEqual(request.data, b"{}")
        self.assertIn("Signature", request.get_header("Authorization"))

    def test_capacity_posts_expected_compute_rest_payload(self):
        api = app.OciApi({"region": "test-region"})
        api.request = mock.Mock(return_value=({"shapeAvailabilities": [{
            "availabilityStatus": "AVAILABLE", "availableCount": 3}]}, {}))
        config = {"compartment_id": "test-compartment", "availability_domain": "test-ad"}
        self.assertEqual(api.capacity(config), ("AVAILABLE", 3))
        method, path, body = api.request.call_args.args
        self.assertEqual((method, path), ("POST", "/20160918/computeCapacityReports"))
        self.assertEqual(json.loads(body), {
            "compartmentId": "test-compartment", "availabilityDomain": "test-ad",
            "shapeAvailabilities": [{"instanceShape": "VM.Standard.A1.Flex",
                                      "instanceShapeConfig": {"ocpus": 2, "memoryInGBs": 12}}],
        })

    def test_logfmt_order_and_quoting(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            app.log("warn", "retrying request", retry_in_seconds=1, detail="a b")
        line = output.getvalue().strip()
        self.assertRegex(line, r'^ts=\S+ level=warn msg="retrying request" host=\S+ module=a1-capacity-alert retry_in_seconds=1 detail="a b"$')

    def test_dry_run_does_not_call_network_or_notifier(self):
        api_factory = mock.Mock(side_effect=AssertionError("network call"))
        notifier = mock.Mock(side_effect=AssertionError("notification"))
        args = mock.Mock(dry_run=True, dry_run_status="AVAILABLE")
        with mock.patch("check_a1_capacity.settings", side_effect=AssertionError("metadata call")):
            self.assertEqual(app.run(args, api_factory=api_factory, notifier=notifier), 0)
        self.assertEqual(json.loads(self.state_path.read_text())["last_status"], "AVAILABLE")


if __name__ == "__main__":
    unittest.main()