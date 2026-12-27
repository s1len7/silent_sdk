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


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class TelegramBridgeTests(unittest.TestCase):
    def test_parse_env_file_handles_quotes_and_comments(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = pathlib.Path(tmp) / ".env"
            env_path.write_text('# comment\nTELEGRAM_BOT_TOKEN="tok_file"\nTELEGRAM_CHAT_ID=\'12345\'\n', encoding="utf-8")
            parsed = tb.parse_env_file(env_path)
            self.assertEqual(parsed["TELEGRAM_BOT_TOKEN"], "tok_file")
            self.assertEqual(parsed["TELEGRAM_CHAT_ID"], "12345")

    def test_bitwarden_takes_priority_over_env_file_and_os_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = pathlib.Path(tmp) / ".env"
            env_path.write_text("TELEGRAM_BOT_TOKEN=tok_file\nTELEGRAM_CHAT_ID=999\n", encoding="utf-8")

            def fake_run(cmd, **_kwargs):
                payload = {
                    "TELEGRAM_BOT_TOKEN": {"login": {"password": "tok_bw"}},
                    "TELEGRAM_CHAT_ID": {"notes": "777"},
                }.get(cmd[3])
                return mock.Mock(returncode=0, stdout=json.dumps(payload)) if payload else mock.Mock(returncode=1, stdout="")

            with mock.patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "tok_os"}, clear=False):
                with mock.patch("subprocess.run", side_effect=fake_run):
                    cfg = tb.load_config(env_file=env_path, bw_cmd="bw", bw_session="sess")
            self.assertEqual(cfg["token"], "tok_bw")
            self.assertEqual(cfg["chat_id"], "777")

    def test_env_file_fallback_when_bitwarden_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = pathlib.Path(tmp) / ".env"
            env_path.write_text("TELEGRAM_BOT_TOKEN=tok_file\nTELEGRAM_CHAT_ID=456\n", encoding="utf-8")
            with mock.patch.dict("os.environ", {"BW_SESSION": "", "TELEGRAM_BOT_TOKEN": ""}, clear=False):
                with mock.patch("shutil.which", return_value=None):
                    cfg = tb.load_config(env_file=env_path)
            self.assertEqual(cfg["token"], "tok_file")
            self.assertEqual(cfg["chat_id"], "456")

    def test_send_message_records_sent_log_and_supports_silent_reply(self):
        captured = {}
        with tempfile.TemporaryDirectory() as tmp:
            sent_log = pathlib.Path(tmp) / "sent.jsonl"

            def fake_urlopen(req, timeout=30):
                captured["body"] = json.loads(req.data.decode("utf-8"))
                return _FakeResp(b'{"ok": true, "result": {"message_id": 42}}')

            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                ok = tb.send_message("a" * 5000, chat_id="123", token="tok_test", silent=True, reply_to=7, sent_log=sent_log)
            self.assertTrue(ok)
            self.assertEqual(len(captured["body"]["text"]), 4096)
            self.assertTrue(captured["body"]["disable_notification"])
            self.assertEqual(captured["body"]["reply_to_message_id"], 7)
            rec = json.loads(sent_log.read_text(encoding="utf-8").strip())
            self.assertEqual(rec["message_id"], 42)

    def test_cleanup_deletes_only_within_48h(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            sent_log = pathlib.Path(tmp) / "sent.jsonl"
            now = 1_000_000
            sent_log.write_text(
                "\n".join([
                    json.dumps({"chat_id": "123", "message_id": 1, "ts": now - 100}),
                    json.dumps({"chat_id": "123", "message_id": 2, "ts": now - 49 * 3600}),
                ]) + "\n",
                encoding="utf-8",
            )

            def fake_urlopen(req, timeout=30):
                calls.append((req.full_url, json.loads(req.data.decode("utf-8"))))
                return _FakeResp(b'{"ok": true, "result": true}')

            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                summary = tb.cleanup_sent(chat_id="123", token="tok_test", sent_log=sent_log, now=now)
            self.assertEqual(summary, {"deleted": 1, "skipped": 1})
            self.assertTrue(calls[0][0].endswith("/deleteMessages"))
            self.assertEqual(calls[0][1]["message_ids"], [1])

    def test_edit_pin_unpin_react_typing_commands(self):
        seen = []

        def fake_urlopen(req, timeout=30):
            seen.append((req.full_url.rsplit("/", 1)[-1], json.loads(req.data.decode("utf-8"))))
            return _FakeResp(b'{"ok": true, "result": true}')

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            self.assertTrue(tb.edit_message(10, "updated", chat_id="123", token="tok"))
            self.assertTrue(tb.pin_message(10, chat_id="123", token="tok", silent=True))
            self.assertTrue(tb.unpin_message("all", chat_id="123", token="tok"))
            self.assertTrue(tb.react_message(10, "✅", chat_id="123", token="tok"))
            self.assertTrue(tb.send_chat_action("typing", chat_id="123", token="tok"))
            self.assertTrue(tb.set_commands("status:상태,cleanup:청소", token="tok"))
        self.assertEqual([m for m, _ in seen], [
            "editMessageText", "pinChatMessage", "unpinAllChatMessages",
            "setMessageReaction", "sendChatAction", "setMyCommands",
        ])

    def test_send_media_posts_multipart(self):
        captured = {}
        with tempfile.TemporaryDirectory() as tmp:
            img = pathlib.Path(tmp) / "test.png"
            img.write_bytes(b"\x89PNG\r\n")
            sent_log = pathlib.Path(tmp) / "sent.jsonl"

            def fake_urlopen(req, timeout=60):
                captured["url"] = req.full_url
                captured["ctype"] = req.headers.get("Content-type") or req.headers.get("Content-Type")
                captured["body"] = req.data
                return _FakeResp(b'{"ok": true, "result": {"message_id": 99}}')

            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                self.assertTrue(tb.send_media("photo", img, caption="hi", chat_id="123", token="tok", sent_log=sent_log))
            self.assertTrue(captured["url"].endswith("/sendPhoto"))
            self.assertIn("multipart/form-data", captured["ctype"])
            self.assertIn(b"test.png", captured["body"])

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
