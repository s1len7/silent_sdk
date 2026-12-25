"""Tests for profile-level delivery ('realtime' | 'poll') and poll_grace_seconds."""
from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bridge  # noqa: E402


class _FakeRest:
    def __init__(self, messages_after=None):
        self.messages_after = list(messages_after or [])
        self.sent = []
        self.sent_event = threading.Event()

    def get_channel_messages(self, channel_id: str, limit: int = 50, after: str | None = None):
        return list(self.messages_after)

    def send_message(self, channel_id: str, content: str, *, reply_to: str | None = None, **kwargs):
        self.sent.append({"channel_id": channel_id, "content": content, "reply_to": reply_to})
        self.sent_event.set()
        return [{"id": "999"}]

    def send_typing(self, channel_id: str):
        pass


class _FailingRelay:
    def call(self, model: str, prompt: str):
        raise ConnectionError("relay unreachable")


class PollDeliveryTests(unittest.TestCase):
    def _base_config(self, profile_extra=None):
        profile = {"token_env": "DISCORD_TEST_TOKEN", "default_model": "cloud-bot"}
        if profile_extra:
            profile.update(profile_extra)
        return {
            "discord_api_base": "https://discord.com/api/v10",
            "relay_url": "http://localhost:14674",
            "allowed_user_ids": ["111111111111111111"],
            "allowed_guild_ids": ["222222222222222222"],
            "profiles": {"cloud": profile},
        }

    def test_validate_config_accepts_realtime_and_poll(self):
        for delivery in ("realtime", "poll"):
            errors, _ = bridge.validate_config(
                self._base_config({"delivery": delivery, "poll_grace_seconds": 600})
            )
            self.assertEqual(errors, [])

    def test_validate_config_rejects_invalid_delivery_and_negative_grace(self):
        errors, _ = bridge.validate_config(self._base_config({"delivery": "carrier_pigeon"}))
        self.assertTrue(any("delivery" in e for e in errors))

        errors, _ = bridge.validate_config(
            self._base_config({"delivery": "poll", "poll_grace_seconds": -5})
        )
        self.assertTrue(any("poll_grace_seconds" in e for e in errors))

    def _make_bridge(self, rest, profile_extra):
        raw = self._base_config(profile_extra)
        cfg = bridge.DiscordConfig(raw)
        b = bridge.DiscordProfileBridge(
            profile_name="cloud",
            profile_cfg={"default_model": "cloud-bot", **profile_extra},
            config=cfg,
            discord_token="tok",
            relay_token="rtok",
            rest=rest,
            relay=_FailingRelay(),
        )
        b.my_id = "555555555555555555"
        return b

    def test_poll_profile_skips_offline_when_reply_arrives_in_grace_window(self):
        rest = _FakeRest(messages_after=[{"id": "101", "author": {"id": "555555555555555555"}}])
        b = self._make_bridge(rest, {"delivery": "poll", "poll_grace_seconds": 0.05})
        msg = {
            "id": "100",
            "guild_id": "222222222222222222",
            "channel_id": "333333333333333333",
            "author": {"id": "111111111111111111", "bot": False},
            "content": "<@555555555555555555> hello",
            "mentions": [{"id": "555555555555555555"}],
        }
        handled = b.handle_message(msg)
        self.assertTrue(handled)
        self.assertEqual(rest.sent, [])
        self.assertFalse(rest.sent_event.wait(0.25))
        self.assertEqual(rest.sent, [])

    def test_poll_profile_sends_offline_after_grace_window_with_no_reply(self):
        rest = _FakeRest(messages_after=[])
        b = self._make_bridge(rest, {"delivery": "poll", "poll_grace_seconds": 0.05})
        msg = {
            "id": "200",
            "guild_id": "222222222222222222",
            "channel_id": "333333333333333333",
            "author": {"id": "111111111111111111", "bot": False},
            "content": "<@555555555555555555> hello",
            "mentions": [{"id": "555555555555555555"}],
        }
        handled = b.handle_message(msg)
        self.assertTrue(handled)
        self.assertEqual(rest.sent, [])
        self.assertTrue(rest.sent_event.wait(1.0))
        self.assertIn("offline", rest.sent[0]["content"])
        self.assertEqual(rest.sent[0]["reply_to"], "200")


if __name__ == "__main__":
    unittest.main()
