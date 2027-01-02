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

    def test_default_state_paths_live_in_tool_state_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = pathlib.Path(tmp) / ".env"
            env_path.write_text("TELEGRAM_BOT_TOKEN=<redacted>\n", encoding="utf-8")
            with mock.patch.dict("os.environ", {"BW_SESSION": ""}, clear=False):
                with mock.patch("shutil.which", return_value=None):
                    cfg = tb.load_config(env_file=env_path)
            state = pathlib.Path(tb.__file__).resolve().parent / "state"
            self.assertEqual(pathlib.Path(cfg["sent_log"]), state / "sent.jsonl")
            self.assertEqual(pathlib.Path(cfg["log"]), state / "messages.jsonl")

    def test_send_message_records_sent_log_and_supports_silent_reply(self):
        captured = []
        with tempfile.TemporaryDirectory() as tmp:
            sent_log = pathlib.Path(tmp) / "sent.jsonl"

            def fake_urlopen(req, timeout=30):
                captured.append(json.loads(req.data.decode("utf-8")))
                return _FakeResp(json.dumps({"ok": True, "result": {"message_id": 41 + len(captured)}}).encode("utf-8"))

            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                ok = tb.send_message("a" * 5000, chat_id="123", token="tok_test", silent=True, reply_to=7, sent_log=sent_log)
            self.assertTrue(ok)
            self.assertEqual([len(c["text"]) for c in captured], [4096, 904])
            self.assertTrue(captured[0]["disable_notification"])
            self.assertEqual(captured[0]["reply_to_message_id"], 7)
            self.assertNotIn("reply_to_message_id", captured[1])
            recs = [json.loads(line) for line in sent_log.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([r["message_id"] for r in recs], [42, 43])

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

    def test_split_text_and_chunked_send(self):
        long_text = ("a" * 3000) + "\n" + ("b" * 3000)
        parts = tb.split_text(long_text, 4096)
        self.assertEqual(parts, ["a" * 3000, "b" * 3000])
        self.assertEqual(len(tb.split_text("x" * 9000, 4096)), 3)

        calls = []

        def fake_call(token, method, payload, timeout=30):
            calls.append((method, payload))
            return {"ok": True, "result": {"message_id": 100 + len(calls)}}

        with tempfile.TemporaryDirectory() as tmp:
            sent_log = pathlib.Path(tmp) / "sent.jsonl"
            with mock.patch.object(tb, "call", side_effect=fake_call):
                ok = tb.send_message(long_text, chat_id="123", token="tok", reply_to=7, sent_log=sent_log)
            self.assertTrue(ok)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0][1].get("reply_to_message_id"), 7)
            self.assertNotIn("reply_to_message_id", calls[1][1])
            lines = sent_log.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)

    def test_jsonl_logs_rotate_at_silent_log_cap(self):
        self.assertEqual(tb.silent_log.MAX_LOG_BYTES, 1_000_000)
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "messages.jsonl"
            path.write_bytes(b"x" * tb.silent_log.MAX_LOG_BYTES)
            tb._append_jsonl(path, {"chat_id": "123", "text": "hi", "date": 1})
            rotated = pathlib.Path(str(path) + ".1")
            self.assertTrue(rotated.exists())
            self.assertEqual(rotated.stat().st_size, tb.silent_log.MAX_LOG_BYTES)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0])["text"], "hi")

    def test_record_sent_rotates_sent_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            sent_log = pathlib.Path(tmp) / "sent.jsonl"
            sent_log.write_bytes(b"y" * tb.silent_log.MAX_LOG_BYTES)
            tb._record_sent(sent_log, "123", 77, now=1000)
            self.assertTrue(pathlib.Path(str(sent_log) + ".1").exists())
            lines = sent_log.read_text(encoding="utf-8").splitlines()
            self.assertEqual(json.loads(lines[0]), {"chat_id": "123", "message_id": 77, "ts": 1000})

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
