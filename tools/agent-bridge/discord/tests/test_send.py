import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import send  # noqa: E402

CONFIG = {
    "allowed_bot_ids": ["111", "222"],
    "profiles": {
        "junie": {"token_env": "DISCORD_JUNIE_TOKEN", "application_id": "111"},
        "kilo": {"token_env": "DISCORD_KILO_TOKEN", "application_id": "222"},
        "outsider": {"token_env": "X", "application_id": "999"},
    },
}


class SendTest(unittest.TestCase):
    def test_resolve_mentions_allowed(self):
        self.assertEqual(send.resolve_mentions(CONFIG, ["kilo"]), ["222"])

    def test_resolve_mentions_rejects_outsider(self):
        with self.assertRaises(ValueError):
            send.resolve_mentions(CONFIG, ["outsider"])

    def test_payload_mentions_only_listed_users(self):
        payload = send.build_payload("hi", ["222"])
        self.assertEqual(payload["content"], "<@222> hi")
        self.assertEqual(payload["allowed_mentions"], {"parse": [], "users": ["222"]})

    def test_send_posts_with_profile_token(self):
        captured = {}

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"id": "42"}'

        def opener(request, timeout=0):
            captured["url"] = request.full_url
            captured["auth"] = request.headers.get("Authorization")
            return Response()

        with patch.dict(os.environ, {"DISCORD_JUNIE_TOKEN": "secret"}):
            result = send.send(CONFIG, "junie", "123", "hi", ["kilo"], opener=opener)
        self.assertEqual(result["id"], "42")
        self.assertTrue(captured["url"].endswith("/channels/123/messages"))
        self.assertEqual(captured["auth"], "Bot secret")


if __name__ == "__main__":
    unittest.main()
