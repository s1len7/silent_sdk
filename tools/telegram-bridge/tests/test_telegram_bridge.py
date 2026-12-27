import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

BRIDGE_DIR = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BRIDGE_DIR))
import telegram_bridge as tb  # noqa: E402


class TelegramBridgeTests(unittest.TestCase):
    def test_parse_env_file_handles_quotes_and_comments(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = pathlib.Path(tmp) / ".env"
            env_path.write_text(
                '# comment\nTELEGRAM_BOT_TOKEN="tok_file"\nTELEGRAM_CHAT_ID=\'12345\'\n',
                encoding="utf-8",
            )
            parsed = tb.parse_env_file(env_path)
            self.assertEqual(parsed["TELEGRAM_BOT_TOKEN"], "tok_file")
            self.assertEqual(parsed["TELEGRAM_CHAT_ID"], "12345")

    def test_bitwarden_takes_priority_over_env_file_and_os_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = pathlib.Path(tmp) / ".env"
            env_path.write_text(
                "TELEGRAM_BOT_TOKEN=tok_file\nTELEGRAM_CHAT_ID=999\n",
                encoding="utf-8",
            )

            def fake_run(cmd, **_kwargs):
                name = cmd[3]
                payload = {
                    "TELEGRAM_BOT_TOKEN": {"login": {"password": "tok_bw"}},
                    "TELEGRAM_CHAT_ID": {"notes": "777"},
                }.get(name)
                if payload is None:
                    return mock.Mock(returncode=1, stdout="")
                return mock.Mock(returncode=0, stdout=json.dumps(payload))

            with mock.patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "tok_os"}, clear=False):
                with mock.patch("subprocess.run", side_effect=fake_run):
                    cfg = tb.load_config(env_file=env_path, bw_cmd="bw", bw_session="sess")
            self.assertEqual(cfg["token"], "tok_bw")
            self.assertEqual(cfg["chat_id"], "777")

    def test_env_file_fallback_when_bitwarden_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = pathlib.Path(tmp) / ".env"
            env_path.write_text(
                "TELEGRAM_BOT_TOKEN=tok_file\nTELEGRAM_CHAT_ID=456\n",
                encoding="utf-8",
            )
            with mock.patch.dict("os.environ", {"BW_SESSION": "", "TELEGRAM_BOT_TOKEN": ""}, clear=False):
                with mock.patch("shutil.which", return_value=None):
                    cfg = tb.load_config(env_file=env_path)
            self.assertEqual(cfg["token"], "tok_file")
            self.assertEqual(cfg["chat_id"], "456")

    def test_send_message_truncates_and_posts_json(self):
        captured = {}

        class FakeResp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        def fake_urlopen(req, timeout=30):
            captured["url"] = req.full_url
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["timeout"] = timeout
            return FakeResp(b'{"ok": true, "result": {"message_id": 1}}')

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            ok = tb.send_message("a" * 5000, chat_id="123", token="tok_test")

        self.assertTrue(ok)
        self.assertEqual(captured["url"], "https://api.telegram.org/bottok_test/sendMessage")
        self.assertEqual(captured["body"]["chat_id"], "123")
        self.assertEqual(len(captured["body"]["text"]), 4096)
        self.assertTrue(captured["body"]["text"].endswith("..."))

    def test_main_send_returns_nonzero_when_missing_creds(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty_env = pathlib.Path(tmp) / "empty.env"
            empty_env.write_text("", encoding="utf-8")
            with mock.patch.dict("os.environ", {"BW_SESSION": "", "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": ""}, clear=False):
                with mock.patch("shutil.which", return_value=None):
                    rc = tb.main(["--send", "hi", "--env-file", str(empty_env)])
            self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
