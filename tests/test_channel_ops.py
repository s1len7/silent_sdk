"""channel_ops 단위 테스트 (네트워크 없이 스크립트된 가짜 Discord 클라이언트).

실행: python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "channel-ops"))

import channel_ops as co  # noqa: E402

UTC = dt.timezone.utc
EPOCH = dt.datetime(2015, 1, 1, tzinfo=UTC)
NOW = dt.datetime(2026, 12, 26, 4, 0, tzinfo=co.KST)
CUTOFF = dt.datetime(2026, 12, 25, 0, 0, tzinfo=co.KST)


def snowflake(when: dt.datetime) -> str:
    """2026년대 실제처럼 보이는 Discord ID(스노우플레이크)를 만든다."""
    seconds = int((when.astimezone(UTC) - EPOCH).total_seconds())
    return str(seconds << 22)


def message(mid: int, content: str, when: dt.datetime, author: str = "alice") -> dict:
    return {
        "id": str(mid),
        "author": {"id": "100", "username": author, "global_name": None},
        "content": content,
        "timestamp": when.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "attachments": [],
        "embeds": [],
    }


def channel(cid: str, name: str, *, when: dt.datetime, parent: str | None = None) -> dict:
    return {
        "id": cid,
        "name": name,
        "type": 0,
        "guild_id": "1",
        "parent_id": parent,
        "created_at": when.isoformat(),
    }


class FakeDiscord(co.DiscordClient):
    """스크립트된 응답과 호출 기록을 갖는 가짜 클라이언트."""

    def __init__(self, channels, messages, *, fail=None, sleeps=None, max_retries=3):
        super().__init__("test-token", sleep=lambda seconds: sleeps.append(seconds))
        self.channels = [dict(item) for item in channels]
        self.messages = {key: list(value) for key, value in messages.items()}
        self.fail = dict(fail or {})
        self.calls: list[dict] = []
        self.sleeps = sleeps if sleeps is not None else []
        self._next_id = 900001
        self._next_mid = 500001

    def _request(self, method, path, *, params=None, json_body=None):
        self.calls.append({"method": method, "path": path, "params": params or {}, "body": json_body})
        failure = self.fail.get((method, path))
        if failure is not None:
            raise failure

        if method == "GET" and path.startswith("/guilds/") and path.endswith("/channels"):
            return self.channels
        if method == "GET" and path.startswith("/channels/") and path.endswith("/messages"):
            channel_id = path.split("/")[2]
            before = (params or {}).get("before")
            page = self.messages.get(channel_id, [])
            if before:
                index = next((i for i, item in enumerate(page) if item["id"] == before), None)
                # 목록은 최신 우선이므로 커서보다 오래된 항목(뒤쪽)만 남긴다.
                page = page[index + 1 :] if index is not None else []
            limit = int((params or {}).get("limit", 100))
            return page[:limit]
        if method == "GET" and path.startswith("/channels/"):
            cid = path.split("/")[2]
            return next(item for item in self.channels if item["id"] == cid)
        if method == "PATCH" and path.startswith("/channels/"):
            cid = path.split("/")[2]
            item = next(entry for entry in self.channels if entry["id"] == cid)
            item["name"] = json_body["name"]
            return item
        if method == "POST" and path.startswith("/guilds/") and path.endswith("/channels"):
            new_id = str(self._next_id)
            self._next_id += 1
            created = {
                "id": new_id,
                "name": json_body["name"],
                "type": 0,
                "guild_id": path.split("/")[2],
                "parent_id": json_body.get("parent_id"),
            }
            self.channels.append(created)
            return created
        if method == "POST" and path.endswith("/messages"):
            cid = path.split("/")[3]
            mid = str(self._next_mid)
            self._next_mid += 1
            self.messages.setdefault(cid, []).insert(
                0, {"id": mid, "content": json_body["content"], "timestamp": co.now_kst().isoformat()}
            )
            return {"id": mid}
        if method == "PUT" and "/pins/" in path:
            return {}
        raise AssertionError(f"unexpected request: {method} {path}")

    def methods(self) -> list[str]:
        return [call["method"] for call in self.calls]

    def paths(self) -> list[str]:
        return [call["path"] for call in self.calls]

    def bodies(self) -> list[dict]:
        return [call["body"] for call in self.calls if call["body"] is not None]


def http_error(code: int, payload: dict, headers=None) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "https://discord.com/api/v10/x", code, "error", headers or {}, io.BytesIO(json.dumps(payload).encode())
    )


class FakeResponse:
    def __init__(self, payload: dict):
        self._payload = json.dumps(payload).encode()

    def read(self) -> bytes:
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


class MaskingTests(unittest.TestCase):
    def test_masks_common_secret_shapes(self):
        masker = co.SecretMasker()
        discord_token = "a" * 24 + "." + "b" * 6 + "." + "c" * 30
        github = "ghp_" + "1" * 36
        text = (
            f"bot {discord_token} and password=\"hunter2\" "
            f"and api_key = sk-1234567890abcdef and https://x.test/a?token=zzz999&y=1 "
            f"and AKIAABCDEFGHIJKLMNOP and {github}"
        )
        masked = masker.mask(text)
        self.assertIn("[REDACTED]", masked)
        for secret in (discord_token, "hunter2", "sk-1234567890abcdef", "zzz999", "AKIAABCDEFGHIJKLMNOP", github):
            self.assertNotIn(secret, masked)
        self.assertIn("y=1", masked)  # 무관한 쿼리는 남긴다

    def test_masks_private_key_block(self):
        key = "-----BEGIN RSA PRIVATE KEY-----\nabc\ndef\n-----END RSA PRIVATE KEY-----"
        masked = co.SecretMasker().mask(f"start\n{key}\nend")
        self.assertNotIn("BEGIN RSA", masked)
        self.assertEqual(masked.count("[REDACTED]"), 1)

    def test_mask_dict_keeps_structure(self):
        masked = co.SecretMasker().mask_dict(
            {"content": "token=abc", "attachments": [{"filename": "a.png", "url": "u?key=kv"}]}
        )
        self.assertEqual(masked["attachments"][0]["filename"], "a.png")
        self.assertNotIn("token=abc", masked["content"])
        self.assertNotIn("key=kv", masked["attachments"][0]["url"])

    def test_does_not_mask_ordinary_text(self):
        text = "채널 백업은 2026-12-26 04:00 KST에 시작했다."
        self.assertEqual(co.SecretMasker().mask(text), text)


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.archive = Path(self.tmp.name) / "archive"

    def test_writes_json_and_md_and_masks_secrets(self):
        chan = channel("100", "general", when=dt.datetime(2026, 1, 1, tzinfo=co.KST))
        messages = [
            message(2, "token=abc123", dt.datetime(2026, 12, 25, 9, 0, tzinfo=co.KST)),
            message(3, "안녕하세요", dt.datetime(2026, 12, 26, 1, 0, tzinfo=co.KST)),
        ]
        chan_obj = co.Channel.from_api(chan)
        message_objs = [co.Message.from_api(raw, "100") for raw in messages]
        result = co.write_backup(chan_obj, message_objs, CUTOFF, self.archive, NOW)
        self.assertEqual(result.message_count, 2)
        self.assertEqual(result.json_path.name, "2026-12-26-general.json")
        self.assertEqual(result.md_path.name, "2026-12-26-general.md")

        payload = json.loads(result.json_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["schema"], "channel-archive/1")
        self.assertEqual(payload["message_count"], 2)
        self.assertEqual([item["id"] for item in payload["messages"]], ["2", "3"])
        self.assertNotIn("abc123", payload["messages"][0]["content"])
        self.assertIn("[REDACTED]", payload["messages"][0]["content"])

        md = result.md_path.read_text(encoding="utf-8")
        self.assertIn("# Channel backup: general", md)
        self.assertIn("안녕하세요", md)
        self.assertEqual(md.count("## "), 2)

    def test_markdown_is_masked_too(self):
        chan = co.Channel.from_api(channel("100", "general", when=dt.datetime(2026, 1, 1, tzinfo=co.KST)))
        raw = message(2, "token=abc123", dt.datetime(2026, 12, 25, 9, 0, tzinfo=co.KST))
        result = co.write_backup(chan, [co.Message.from_api(raw, "100")], CUTOFF, self.archive, NOW)
        md = result.md_path.read_text(encoding="utf-8")
        self.assertNotIn("abc123", md)
        self.assertIn("[REDACTED]", md)

    def test_fetch_since_excludes_before_cutoff_and_pages(self):
        cid = "100"
        messages = [
            message(1000 + i, f"m{i}", dt.datetime(2026, 12, 10, 0, 0, tzinfo=co.KST) + dt.timedelta(hours=i))
            for i in range(250)
        ]
        messages += [
            message(2000 + i, f"recent{i}", dt.datetime(2026, 12, 26, 0, 0, tzinfo=co.KST) + dt.timedelta(minutes=i))
            for i in range(150)
        ]
        # Discord는 최신 메시지를 먼저 주므로 ID 내림차순(최신 우선)으로 맞춘다.
        messages.sort(key=lambda item: int(item["id"]), reverse=True)
        fake = FakeDiscord([channel(cid, "general", when=dt.datetime(2026, 1, 1, tzinfo=co.KST))], {cid: messages})
        fetched, truncated = co.fetch_since(fake, cid, CUTOFF, page_size=100, max_pages=200)
        self.assertFalse(truncated)
        self.assertEqual(len(fetched), 150)
        self.assertEqual([item.id for item in fetched[:3]], ["2000", "2001", "2002"])
        self.assertEqual([item.id for item in fetched[-3:]], ["2147", "2148", "2149"])
        self.assertTrue(all(item.timestamp >= CUTOFF for item in fetched))
        # 최신부터 페이지를 넘기고, before로 다음 페이지를 요청한다
        self.assertEqual(fake.calls[0]["params"].get("before"), None)
        self.assertTrue(all(call["params"].get("before") for call in fake.calls[1:]))

    def test_truncated_when_max_pages_reached(self):
        cid = "100"
        messages = [
            message(1000 + i, f"m{i}", dt.datetime(2026, 12, 26, 0, 0, tzinfo=co.KST) + dt.timedelta(minutes=i))
            for i in range(250)
        ]
        fake = FakeDiscord([channel(cid, "general", when=dt.datetime(2026, 1, 1, tzinfo=co.KST))], {cid: messages})
        _, truncated = co.fetch_since(fake, cid, CUTOFF, page_size=100, max_pages=2)
        self.assertTrue(truncated)
        self.assertEqual(len(fake.calls), 2)


class RotationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_needs_rotation_boundaries(self):
        self.assertFalse(co.needs_rotation(200, 6.9, 200, 7))
        self.assertTrue(co.needs_rotation(201, 0.1, 200, 7))
        self.assertTrue(co.needs_rotation(1, 7.0, 200, 7))
        self.assertFalse(co.needs_rotation(0, 6.99, 200, 7))

    def test_dry_run_plans_rotation_but_never_writes_channels(self):
        cid = "100"
        msgs = [message(1000 + i, f"m{i}", dt.datetime(2026, 12, 26, 0, 0, tzinfo=co.KST) + dt.timedelta(minutes=i)) for i in range(300)]
        fake = FakeDiscord([channel(cid, "general", when=dt.datetime(2026, 1, 1, tzinfo=co.KST))], {cid: msgs})
        cfg = co.Config(
            guild_id="1",
            archive_dir=Path(self.tmp.name) / "archive",
            apply=False,
            cutoff=CUTOFF,
        )
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = co.run(cfg, fake, now=NOW)
        self.assertEqual(code, 0)
        self.assertTrue(set(fake.methods()) == {"GET"}, fake.methods())
        self.assertIn("planned=1", buffer.getvalue())
        backups = list((Path(self.tmp.name) / "archive").glob("*.json"))
        self.assertEqual(len(backups), 1)

    def test_apply_rotates_in_safe_order_and_never_deletes(self):
        cid = "100"
        msgs = [message(1000 + i, f"m{i}", dt.datetime(2026, 12, 26, 0, 0, tzinfo=co.KST) + dt.timedelta(minutes=i)) for i in range(300)]
        chan = channel(cid, "general", when=dt.datetime(2026, 1, 1, tzinfo=co.KST), parent="500")
        fake = FakeDiscord([chan], {cid: msgs})
        cfg = co.Config(
            guild_id="1",
            archive_dir=Path(self.tmp.name) / "archive",
            apply=True,
            cutoff=CUTOFF,
        )
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = co.run(cfg, fake, now=NOW)
        self.assertEqual(code, 0)
        self.assertNotIn("DELETE", fake.methods())
        order = fake.paths()
        create_index = next(i for i, path in enumerate(order) if path == "/guilds/1/channels")
        rename_index = next(i for i, path in enumerate(order) if path == "/channels/100")
        post_index = next(i for i, path in enumerate(order) if path == "/channels/900001/messages")
        pin_index = next(
            i for i, call in enumerate(fake.calls) if call["method"] == "PUT" and "/pins/" in call["path"]
        )
        self.assertLess(create_index, rename_index)
        self.assertLess(rename_index, post_index)
        self.assertLess(post_index, pin_index)
        self.assertTrue(fake.calls[pin_index]["path"].startswith("/channels/900001/pins/"))

        bodies = fake.bodies()
        self.assertEqual(bodies[0]["name"], "general")
        self.assertEqual(bodies[0]["parent_id"], "500")
        rename = next(call for call in fake.calls if call["method"] == "PATCH")
        self.assertEqual(rename["body"]["name"], "archive-2026-12-general")
        notice = next(body["content"] for body in bodies if "content" in body and "[공지]" in body["content"])
        self.assertIn("[공지]", notice)
        self.assertIn("archive-2026-12-general", notice)
        self.assertIn(f"https://discord.com/channels/1/{cid}", notice)
        self.assertIn("900001", notice)
        self.assertIn("삭제되지 않았습니다", notice)
        out = buffer.getvalue()
        self.assertIn("NEW_CHANNEL_ID 900001", out)
        self.assertIn("rotated=1", out)

    def test_apply_reuses_existing_new_channel_without_creating(self):
        cid_old = "100"
        cid_new = snowflake(NOW)
        msgs = [message(1000 + i, f"m{i}", dt.datetime(2026, 12, 26, 0, 0, tzinfo=co.KST) + dt.timedelta(minutes=i)) for i in range(300)]
        fake = FakeDiscord(
            [
                channel(cid_old, "general", when=dt.datetime(2026, 1, 1, tzinfo=co.KST)),
                channel(cid_new, "general", when=NOW),
            ],
            {cid_old: msgs, cid_new: [message(1, "hello", NOW)]},
        )
        cfg = co.Config(
            guild_id="1",
            archive_dir=Path(self.tmp.name) / "archive",
            apply=True,
            cutoff=CUTOFF,
        )
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = co.run(cfg, fake, now=NOW)
        self.assertEqual(code, 0)
        creates = [call for call in fake.calls if call["method"] == "POST" and call["path"] == "/guilds/1/channels"]
        self.assertEqual(len(creates), 0)
        renames = [call for call in fake.calls if call["method"] == "PATCH"]
        self.assertEqual([call["path"] for call in renames], ["/channels/100"])
        self.assertEqual(renames[0]["body"]["name"], "archive-2026-12-general")
        out = buffer.getvalue()
        self.assertIn("existing new channel", out)
        self.assertIn(f"new_channel_id={cid_new}", out)

    def test_apply_copies_permission_overwrites(self):
        cid = "100"
        msgs = [message(1000 + i, f"m{i}", dt.datetime(2026, 12, 26, 0, 0, tzinfo=co.KST) + dt.timedelta(minutes=i)) for i in range(300)]
        chan = channel(cid, "staff-only", when=dt.datetime(2026, 1, 1, tzinfo=co.KST))
        chan["permission_overwrites"] = [{"id": "4321", "type": 1, "allow": 0, "deny": 1024}]
        fake = FakeDiscord([chan], {cid: msgs})
        cfg = co.Config(
            guild_id="1",
            archive_dir=Path(self.tmp.name) / "archive",
            apply=True,
            cutoff=CUTOFF,
        )
        with redirect_stdout(io.StringIO()):
            code = co.run(cfg, fake, now=NOW)
        self.assertEqual(code, 0)
        create = next(call for call in fake.calls if call["method"] == "POST" and call["path"] == "/guilds/1/channels")
        self.assertEqual(create["body"]["permission_overwrites"], chan["permission_overwrites"])

    def test_apply_skips_when_archive_name_already_exists(self):
        cid_old = "100"
        archive = channel(snowflake(dt.datetime(2026, 12, 20, tzinfo=co.KST)), "archive-2026-12-general", when=dt.datetime(2026, 12, 20, tzinfo=co.KST))
        msgs = [message(1000 + i, f"m{i}", dt.datetime(2026, 12, 26, 0, 0, tzinfo=co.KST) + dt.timedelta(minutes=i)) for i in range(300)]
        fake = FakeDiscord(
            [channel(cid_old, "general", when=dt.datetime(2026, 1, 1, tzinfo=co.KST)), archive],
            {cid_old: msgs},
        )
        cfg = co.Config(
            guild_id="1",
            archive_dir=Path(self.tmp.name) / "archive",
            apply=True,
            cutoff=CUTOFF,
        )
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = co.run(cfg, fake, now=NOW)
        self.assertEqual(code, 1)
        self.assertNotIn("PATCH", fake.methods())
        self.assertNotIn("POST", fake.methods())
        self.assertIn("name conflict", buffer.getvalue())

    def test_archived_channel_is_skipped(self):
        old = snowflake(dt.datetime(2026, 1, 1, tzinfo=co.KST))
        archive = channel(old, "archive-2026-12-general", when=dt.datetime(2026, 1, 1, tzinfo=co.KST))
        fake = FakeDiscord([archive], {old: [message(1, "hi", NOW)]})
        cfg = co.Config(
            guild_id="1",
            archive_dir=Path(self.tmp.name) / "archive",
            apply=False,
            cutoff=CUTOFF,
        )
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = co.run(cfg, fake, now=NOW)
        self.assertEqual(code, 0)
        self.assertIn("skipped_archived=1", buffer.getvalue())
        self.assertNotIn("PATCH", fake.methods())


class ClientTests(unittest.TestCase):
    def test_429_retries_then_succeeds(self):
        sleeps: list[float] = []
        client = co.DiscordClient("token", max_retries=2, sleep=sleeps.append)
        answers = [
            http_error(429, {"retry_after": 0.25}),
            FakeResponse({"id": "1", "name": "general"}),
        ]
        with mock.patch("urllib.request.urlopen", side_effect=answers):
            result = client._request("GET", "/channels/1")
        self.assertEqual(result["name"], "general")
        self.assertEqual(len(sleeps), 1)
        self.assertAlmostEqual(sleeps[0], 0.25)
        self.assertEqual(len(client.requests), 2)

    def test_429_exhausts_retries_and_raises(self):
        sleeps: list[float] = []
        client = co.DiscordClient("token", max_retries=2, sleep=sleeps.append)
        attempts = {"n": 0}

        def always_429(*args, **kwargs):
            attempts["n"] += 1
            raise http_error(429, {"retry_after": 0.01})

        with mock.patch("urllib.request.urlopen", side_effect=always_429):
            with self.assertRaises(co.RateLimited):
                client._request("GET", "/channels/1")
        self.assertEqual(len(sleeps), 2)
        self.assertEqual(attempts["n"], 3)

    def test_403_reports_route_and_masks_secret_in_detail(self):
        token = "a" * 24 + "." + "b" * 6 + "." + "c" * 30
        client = co.DiscordClient(token, max_retries=0)
        body = {"message": "Missing Permissions", "authorization": token}
        with mock.patch("urllib.request.urlopen", side_effect=[http_error(403, body)]):
            with self.assertRaises(co.PermissionDenied) as ctx:
                client._request("PATCH", "/channels/1", json_body={"name": "x"})
        self.assertIn("403", str(ctx.exception))
        self.assertIn("/channels/1", str(ctx.exception))
        self.assertNotIn(token, str(ctx.exception))

    def test_401_mentions_token_check(self):
        client = co.DiscordClient("token", max_retries=0)
        with mock.patch("urllib.request.urlopen", side_effect=[http_error(401, {"message": "Unauthorized"})]):
            with self.assertRaises(co.ChannelOpsAuthError):
                client._request("GET", "/channels/1")

    def test_no_delete_method_exists(self):
        self.assertFalse(hasattr(co.DiscordClient, "delete_channel"))
        self.assertFalse(hasattr(co.DiscordClient, "delete_message"))


class EnvFileTests(unittest.TestCase):
    def test_loads_env_file_without_overriding(self):
        with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False, encoding="utf-8") as handle:
            handle.write("# comment\nDISCORD_BOT_TOKEN=from-file\nCHANNEL_OPS_GUILD_ID=123\nNOEQUALS_LINE\n")
            path = handle.name
        self.addCleanup(os.unlink, path)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DISCORD_BOT_TOKEN", None)
            os.environ.pop("CHANNEL_OPS_GUILD_ID", None)
            self.assertEqual(co._load_env_file(path), 2)
            self.assertEqual(os.environ["DISCORD_BOT_TOKEN"], "from-file")
            self.assertEqual(os.environ["CHANNEL_OPS_GUILD_ID"], "123")
            self.assertNotIn("NOEQUALS_LINE", os.environ)

            with mock.patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "existing"}, clear=False):
                co._load_env_file(path)
                self.assertEqual(os.environ["DISCORD_BOT_TOKEN"], "existing")


class ConfigTests(unittest.TestCase):
    def test_defaults_are_dry_run_with_yesterday_cutoff(self):
        args = co._build_parser().parse_args(["--guild-id", "42", "--archive-dir", "tmp/archive"])
        cfg = co._config_from_args(args)
        self.assertFalse(cfg.apply)
        self.assertEqual(cfg.max_messages, co.DEFAULT_MAX_MESSAGES)
        self.assertEqual(cfg.max_days, co.DEFAULT_MAX_DAYS)
        self.assertIsNone(cfg.cutoff)

        run_now = dt.datetime(2026, 12, 26, 4, 0, tzinfo=co.KST)
        cutoff = cfg.cutoff or (run_now.replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=1))
        self.assertEqual(cutoff, dt.datetime(2026, 12, 25, 0, 0, tzinfo=co.KST))

    def test_since_and_limits_from_args(self):
        args = co._build_parser().parse_args(
            ["--guild-id", "42", "--apply", "--since", "2026-12-20", "--max-messages", "50", "--max-days", "3", "--max-pages", "5"]
        )
        cfg = co._config_from_args(args)
        self.assertTrue(cfg.apply)
        self.assertEqual(cfg.cutoff, dt.datetime(2026, 12, 20, 0, 0, tzinfo=co.KST))
        self.assertEqual(cfg.max_messages, 50)
        self.assertEqual(cfg.max_days, 3)
        self.assertEqual(cfg.max_pages, 5)

    def test_apply_and_dry_run_are_exclusive(self):
        with self.assertRaises(SystemExit) as ctx:
            co._build_parser().parse_args(["--guild-id", "1", "--apply", "--dry-run"])
        self.assertEqual(ctx.exception.code, 2)

    def test_read_token_from_env_and_file(self):
        with mock.patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "env-token"}, clear=False):
            self.assertEqual(co._read_token(None), "env-token")
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as handle:
            handle.write("# comment\nDISCORD_BOT_TOKEN=file-token\n")
            path = handle.name
        self.addCleanup(os.unlink, path)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DISCORD_BOT_TOKEN", None)
            self.assertEqual(co._read_token(path), "file-token")

    def test_read_token_missing_raises_without_value(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DISCORD_BOT_TOKEN", None)
            with self.assertRaises(co.ChannelOpsError) as ctx:
                co._read_token(None)
        self.assertIn("not found", str(ctx.exception).lower())

    def test_select_channels_explicit_missing_id_raises(self):
        with self.assertRaises(co.ChannelOpsError):
            co.select_channels([channel("1", "general", when=NOW)], co.Config(guild_id="1", channel_ids=["999"]))


class MockDiscordServer:
    """로컬 HTTP 서버가 Discord REST 최소 응답을 흉내낸다(테스트 전용)."""

    def __init__(self, channels, messages, fail_first_message_429=False):
        self.channels = [dict(item) for item in channels]
        self.messages = {key: list(value) for key, value in messages.items()}
        self.requests: list[tuple[str, str]] = []
        self._lock = threading.Lock()
        self._fail_429 = fail_first_message_429
        self._sent_429 = False
        self._next_channel_id = 800001
        self._next_message_id = 900001
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def _send(self, code, payload):
                body = json.dumps(payload, ensure_ascii=False).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _record(self, method):
                with outer._lock:
                    outer.requests.append((method, urlparse(self.path).path))

            def do_GET(self):
                self._record("GET")
                parsed = urlparse(self.path)
                path = parsed.path
                params = parse_qs(parsed.query)
                if path == "/guilds/1/channels":
                    return self._send(200, outer.channels)
                if path.startswith("/channels/") and path.endswith("/messages"):
                    cid = path.split("/")[2]
                    if outer._fail_429 and not outer._sent_429:
                        outer._sent_429 = True
                        return self._send(429, {"retry_after": 0, "global": False})
                    page = outer.messages.get(cid, [])
                    before = (params.get("before") or [None])[0]
                    if before:
                        index = next((i for i, item in enumerate(page) if item["id"] == before), None)
                        page = page[index + 1 :] if index is not None else []
                    limit = int((params.get("limit") or ["100"])[0])
                    return self._send(200, page[:limit])
                if path.startswith("/channels/"):
                    cid = path.split("/")[2]
                    return self._send(200, next(c for c in outer.channels if c["id"] == cid))
                return self._send(404, {"message": "unknown"})

            def do_PATCH(self):
                self._record("PATCH")
                cid = urlparse(self.path).path.split("/")[2]
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                item = next(c for c in outer.channels if c["id"] == cid)
                item["name"] = body["name"]
                return self._send(200, item)

            def do_POST(self):
                self._record("POST")
                path = urlparse(self.path).path
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                if path.startswith("/guilds/") and path.endswith("/channels"):
                    new_id = str(outer._next_channel_id)
                    outer._next_channel_id += 1
                    created = {
                        "id": new_id,
                        "name": body["name"],
                        "type": 0,
                        "guild_id": path.split("/")[2],
                        "parent_id": body.get("parent_id"),
                    }
                    outer.channels.append(created)
                    return self._send(200, created)
                if path.endswith("/messages"):
                    cid = path.split("/")[2]
                    mid = str(outer._next_message_id)
                    outer._next_message_id += 1
                    outer.messages.setdefault(cid, []).insert(
                        0, {"id": mid, "content": body["content"], "timestamp": co.now_kst().isoformat()}
                    )
                    return self._send(200, {"id": mid})
                return self._send(404, {"message": "unknown"})

            def do_PUT(self):
                self._record("PUT")
                return self._send(200, {})

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base_url = f"http://127.0.0.1:{self._httpd.server_port}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc_info):
        self._httpd.shutdown()
        self._httpd.server_close()

    def methods(self) -> list[str]:
        return [method for method, _ in self.requests]

    def paths(self) -> list[str]:
        return [path for _, path in self.requests]


class EndToEndTests(unittest.TestCase):
    """로컬 HTTP 서버로 실제 urllib 경로와 백업·회전 흐름을 확인한다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _server(self, *, messages=300, fail_429=False):
        cid = "100"
        chan = channel(cid, "general", when=dt.datetime(2026, 1, 1, tzinfo=co.KST), parent="500")
        msgs = [
            message(100000 + i, f"m{i}", dt.datetime(2026, 12, 26, 0, 0, tzinfo=co.KST) - dt.timedelta(minutes=i))
            for i in range(messages)
        ]
        return MockDiscordServer([chan], {cid: msgs}, fail_first_message_429=fail_429)

    def test_dry_run_writes_backup_and_never_writes_channels(self):
        with self._server() as server:
            client = co.DiscordClient("test-token", base_url=server.base_url, sleep=lambda seconds: None)
            cfg = co.Config(
                guild_id="1",
                archive_dir=Path(self.tmp.name) / "archive",
                apply=False,
                cutoff=CUTOFF,
            )
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = co.run(cfg, client, now=NOW)
            self.assertEqual(code, 0)
            self.assertTrue(set(server.methods()) <= {"GET"}, server.methods())
            self.assertIn("planned=1", buffer.getvalue())
            backups = list((Path(self.tmp.name) / "archive").glob("*.json"))
            self.assertEqual(len(backups), 1)
            payload = json.loads(backups[0].read_text(encoding="utf-8"))
            self.assertEqual(payload["message_count"], 300)

    def test_apply_rotates_and_pins_notice_against_local_api(self):
        with self._server() as server:
            client = co.DiscordClient("test-token", base_url=server.base_url, sleep=lambda seconds: None)
            cfg = co.Config(
                guild_id="1",
                archive_dir=Path(self.tmp.name) / "archive",
                apply=True,
                cutoff=CUTOFF,
            )
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = co.run(cfg, client, now=NOW)
            self.assertEqual(code, 0)
            self.assertNotIn("DELETE", server.methods())
            self.assertEqual(sum(1 for method, path in server.requests if method == "POST" and path == "/guilds/1/channels"), 1)
            self.assertIn("/channels/100", [path for method, path in server.requests if method == "PATCH"])
            self.assertIn("/channels/800001/messages", [path for method, path in server.requests if method == "POST"])
            self.assertTrue(
                any(path.startswith("/channels/800001/pins/") for method, path in server.requests if method == "PUT")
            )
            self.assertIn("NEW_CHANNEL_ID 800001", buffer.getvalue())
            notice = server.messages["800001"][0]["content"]
            self.assertIn("[공지]", notice)
            self.assertIn("archive-2026-12-general", notice)
            self.assertIn(f"https://discord.com/channels/1/100", notice)

    def test_429_on_first_request_is_retried_over_http(self):
        with self._server(messages=5, fail_429=True) as server:
            client = co.DiscordClient("test-token", base_url=server.base_url, sleep=lambda seconds: None)
            cfg = co.Config(
                guild_id="1",
                archive_dir=Path(self.tmp.name) / "archive",
                apply=False,
                cutoff=CUTOFF,
            )
            with redirect_stdout(io.StringIO()):
                code = co.run(cfg, client, now=NOW)
            self.assertEqual(code, 0)
            self.assertEqual(server.requests.count(("GET", "/channels/100/messages")), 2)

    def test_main_reads_token_from_env_file_and_dry_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("DISCORD_BOT_TOKEN=cli-token\n", encoding="utf-8")
            with self._server(messages=5) as server:
                with mock.patch.dict(os.environ, {}, clear=False):
                    os.environ.pop("DISCORD_BOT_TOKEN", None)
                    buffer = io.StringIO()
                    with redirect_stdout(buffer):
                        code = co.main(
                            [
                                "--guild-id",
                                "1",
                                "--base-url",
                                server.base_url,
                                "--archive-dir",
                                str(Path(tmp) / "archive"),
                                "--log-file",
                                str(Path(tmp) / "ops.log"),
                                "--env-file",
                                str(env_path),
                            ]
                        )
            self.assertEqual(code, 0)
            self.assertIn("planned=1", buffer.getvalue())
            self.assertTrue(list((Path(tmp) / "archive").glob("*.json")))


class SharedLogTests(unittest.TestCase):
    def _load(self, path: Path, name: str):
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_uses_shared_log_module_without_vendored_copy(self):
        shared = ROOT / "tools/silent-log/silent_log.py"
        self.assertTrue(shared.is_file())
        self.assertFalse((ROOT / "tools" / "channel-ops" / "silent_log.py").exists())
        self.assertEqual(Path(co.silent_log.__file__).resolve(), shared.resolve())

    def test_shared_log_format_line(self):
        line = co.silent_log.format_line("warn", 'has "quotes"', {"reason": "a b"}, module="mod")
        self.assertIn("level=warn", line)
        self.assertIn('msg="has \\"quotes\\""', line)
        self.assertIn('reason="a b"', line)
        self.assertIn("module=mod", line)

    def test_shared_log_matches_original_byte_forever(self):
        # 공용 모듈을 직접 로드해 같은 함수가 같은 줄을 내는지 확인한다(ts·host 제외).
        original = self._load(ROOT / "tools/silent-log/silent_log.py", "silent_log_original")
        cases = [
            ("info", "hello world", None),
            ("warn", 'has "quotes" and =equals', {"result": "OK", "reason": "a b"}),
            ("error", "line\nbreak", {"detail": '{"code":3}', "exit_code": 1}),
            ("debug", "한글 텍스트", None),
            ("info", "", {}),
            ("warn", "back\\slash", {"note": "tab\there"}),
        ]
        for level, msg, fields in cases:
            fields = fields or {}
            expected = re.sub(r"^ts=\S+ ", "", original.format_line(level, msg, fields, module="mod"))
            expected = re.sub(r" host=\S+", "", expected)
            actual = re.sub(r"^ts=\S+ ", "", co.silent_log.format_line(level, msg, fields, module="mod"))
            actual = re.sub(r" host=\S+", "", actual)
            self.assertEqual(expected, actual, msg=msg)


if __name__ == "__main__":
    unittest.main()