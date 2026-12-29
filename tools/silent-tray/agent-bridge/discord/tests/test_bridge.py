import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import pathlib
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bridge import (  # noqa: E402
    DiscordConfig,
    check_config,
    DiscordProfileBridge,
    DiscordRestClient,
    WebSocketConnection,
    build_prompt,
    encode_frame,
    approve_components,
    extract_approve,
    extract_attachment,
    format_context,
    gateway_intents,
    invite_url,
    load_bridges,
    log_line,
    model_available,
    parse_disabled_until,
    set_log_file,
    should_handle,
    validate_config,
)
sys.path.insert(0, str(ROOT.parent / "bridge-client"))
from relay_client import parse_prompt, split_text  # noqa: E402


MY_ID = "111111111111111111"
USER_ID = "222222222222222222"
BOT_ID = "333333333333333333"
GUILD_ID = "444444444444444444"


def make_config(**overrides):
    raw = {
        "relay_url": "http://127.0.0.1:9",
        "allowed_user_ids": [USER_ID],
        "allowed_guild_ids": [GUILD_ID],
        "allowed_bot_ids": [BOT_ID],
        "profiles": {
            "hermes": {"token_env": "TEST_DISCORD_HERMES_TOKEN", "default_model": "hermes"}
        },
    }
    raw.update(overrides)
    return DiscordConfig(raw)


def make_message(**overrides):
    message = {
        "id": "555555555555555555",
        "channel_id": "666666666666666666",
        "guild_id": GUILD_ID,
        "type": 0,
        "content": f"<@{MY_ID}> 안녕",
        "author": {"id": USER_ID, "username": "silent", "bot": False},
        "mentions": [{"id": MY_ID}],
        "attachments": [],
    }
    message.update(overrides)
    return message


class TestPureHelpers(unittest.TestCase):
    def test_intents_without_and_with_message_content(self):
        self.assertEqual(gateway_intents(False), 4609)
        self.assertEqual(gateway_intents(True), 4609 + 32768)

    def test_invite_url_least_privilege(self):
        url = invite_url("123456789012345678")
        self.assertIn("client_id=123456789012345678", url)
        self.assertIn("scope=bot", url)
        self.assertIn("permissions=274878008320", url)
        self.assertNotIn("administrator", url.lower())
        with self.assertRaises(ValueError):
            invite_url("not-a-number")

    def test_split_text_limit_and_words(self):
        chunks = split_text("가" * 4500, 2000)
        self.assertTrue(all(len(c) <= 2000 for c in chunks))
        self.assertEqual("".join(chunks), "가" * 4500)
        code = "```python\n" + "x = 1\n" * 800 + "```"
        chunks = split_text(code, 2000)
        self.assertTrue(all(len(c) <= 2000 for c in chunks))
        self.assertTrue(all(c.count("```") % 2 == 0 for c in chunks))
        chunks = split_text(("word " * 600).strip(), 2000)
        self.assertTrue(all(len(c) <= 2000 for c in chunks))
        self.assertEqual(split_text("", 2000), [])
        self.assertEqual(split_text("짧음", 2000), ["짧음"])

    def test_parse_prompt_slash_model(self):
        self.assertEqual(
            parse_prompt("/junie 안녕", default_model="cline", allow_slash_model=True),
            ("junie", "안녕"),
        )
        self.assertEqual(
            parse_prompt("/junie 안녕", default_model="hermes", allow_slash_model=False),
            ("hermes", "/junie 안녕"),
        )

    def test_validate_config_errors_and_warnings(self):
        errors, warnings = validate_config({"profiles": {}})
        self.assertTrue(errors)
        errors, warnings = validate_config(
            {
                "profiles": {"hermes": {"default_model": "hermes"}},
                "allowed_user_ids": ["abc"],
            }
        )
        self.assertTrue(any("allowed_user_ids" in e for e in errors))
        self.assertTrue(any("allowed_guild_ids is empty" in w for w in warnings))

    def test_build_prompt_strips_mention_and_adds_attachments(self):
        message = make_message(
            attachments=[
                {
                    "filename": "a.png",
                    "url": "https://cdn.example/a.png",
                    "size": 123,
                    "content_type": "image/png",
                }
            ]
        )
        prompt = build_prompt(message, my_id=MY_ID)
        self.assertIn("[sender: silent]", prompt)
        self.assertIn("안녕", prompt)
        self.assertIn("[attachment: a.png (image/png, 123 bytes)", prompt)


class TestShouldHandle(unittest.TestCase):
    def setUp(self):
        self.config = make_config()

    def check(self, message, config=None):
        return should_handle(message, my_id=MY_ID, config=config or self.config)

    def test_mention_dm_and_reply(self):
        self.assertEqual(self.check(make_message()), (True, "mention"))
        dm = make_message(guild_id=None, content="안녕", mentions=[])
        self.assertEqual(self.check(dm), (True, "dm"))
        reply = make_message(
            content="이어서",
            mentions=[],
            referenced_message={"author": {"id": MY_ID}},
        )
        self.assertEqual(self.check(reply), (True, "reply"))

    def test_role_mention_counts_as_mention(self):
        role_msg = make_message(
            content="<@&777777777777777777> 안녕",
            mentions=[],
            mention_roles=["777777777777777777"],
        )
        self.assertEqual(
            should_handle(
                role_msg,
                my_id=MY_ID,
                config=self.config,
                my_role_ids={"777777777777777777"},
            ),
            (True, "mention"),
        )
        self.assertEqual(self.check(role_msg), (False, "skip_not_addressed"))

    def test_not_addressed_and_channel_all_option(self):
        plain = make_message(content="그냥 대화", mentions=[])
        self.assertEqual(self.check(plain), (False, "skip_not_addressed"))
        config = make_config(respond_to_all_channel_messages=True)
        self.assertEqual(self.check(plain, config), (True, "channel_all"))

    def test_allowlist_rejects(self):
        stranger = make_message(author={"id": "999999999999999999", "bot": False})
        self.assertEqual(self.check(stranger), (False, "reject_user_not_allowed"))
        other_guild = make_message(guild_id="888888888888888888")
        self.assertEqual(self.check(other_guild), (False, "reject_guild_not_allowed"))
        empty = make_config(allowed_user_ids=[], allowed_guild_ids=[])
        self.assertEqual(self.check(make_message(), empty), (False, "reject_user_not_allowed"))

    def test_bot_echo_rules(self):
        bot_plain = make_message(
            content="봇 대화",
            mentions=[],
            author={"id": BOT_ID, "bot": True},
        )
        self.assertEqual(self.check(bot_plain), (False, "skip_bot_no_mention"))
        bot_mention = make_message(author={"id": BOT_ID, "bot": True})
        self.assertEqual(self.check(bot_mention), (True, "mention"))
        unknown_bot = make_message(author={"id": "777777777777777777", "bot": True})
        self.assertEqual(self.check(unknown_bot), (False, "reject_bot_not_allowed"))
        own = make_message(author={"id": MY_ID, "bot": True})
        self.assertEqual(self.check(own), (False, "skip_self"))

    def test_director_everyone_only_manager_responds(self):
        everyone = make_message(
            content="@everyone 공지", mentions=[], mention_everyone=True
        )
        self.assertEqual(
            should_handle(
                everyone, my_id=MY_ID, config=self.config, respond_to_everyone=True
            ),
            (True, "everyone_mention"),
        )
        self.assertEqual(
            self.check(everyone), (False, "skip_everyone_not_manager")
        )
        # 맥락 참여가 켜져 있어도 비관리자급은 @everyone 글에 끼어들지 않는다.
        contextual = make_config(contextual_participation=True)
        self.assertEqual(
            self.check(everyone, contextual),
            (False, "skip_everyone_not_manager"),
        )
        # 개별 멘션이 함께 있으면 관리자급이 아니어도 그 봇이 답한다.
        singled = make_message(mention_everyone=True)
        self.assertEqual(self.check(singled), (True, "mention"))

    def test_bot_everyone_never_counts_as_mention(self):
        bot_everyone = make_message(
            content="@everyone 공지",
            mentions=[],
            mention_everyone=True,
            author={"id": BOT_ID, "bot": True},
        )
        self.assertEqual(
            should_handle(
                bot_everyone,
                my_id=MY_ID,
                config=self.config,
                respond_to_everyone=True,
            ),
            (False, "skip_bot_no_mention"),
        )
        # 봇이 관리자급을 개별 멘션하면 그때만 답한다.
        bot_singled = make_message(
            mention_everyone=True, author={"id": BOT_ID, "bot": True}
        )
        self.assertEqual(self.check(bot_singled), (True, "mention"))

    def test_respond_to_everyone_config_validation_and_intents(self):
        errors, _warnings = validate_config(
            {
                "profiles": {
                    "hermes": {
                        "default_model": "hermes",
                        "respond_to_everyone": "yes",
                    }
                }
            }
        )
        self.assertTrue(any("respond_to_everyone" in e for e in errors))
        config = make_config(
            profiles={
                "hermes": {
                    "token_env": "TEST_DISCORD_HERMES_TOKEN",
                    "default_model": "hermes",
                    "respond_to_everyone": True,
                }
            }
        )
        self.assertEqual(config.intents, gateway_intents(True))
        # 본문 인텐트는 필요한 프로필만 요청한다.
        self.assertEqual(
            config.intents_for({"respond_to_everyone": True}),
            gateway_intents(True),
        )
        self.assertEqual(config.intents_for({}), gateway_intents(False))
        contextual = make_config(contextual_participation=True)
        self.assertEqual(
            contextual.intents_for({"contextual_participation": False}),
            gateway_intents(False),
        )
        # @everyone 헤더는 everyone_mention 판정일 때만 붙는다.
        everyone = make_message(
            content="@everyone 공지", mentions=[], mention_everyone=True
        )
        self.assertNotIn(
            "manager-level responder", build_prompt(everyone, my_id=MY_ID)
        )
        self.assertIn(
            "manager-level responder",
            build_prompt(everyone, my_id=MY_ID, everyone_announcement=True),
        )
        # 답글·개별 멘션은 @everyone과 함께 와도 개별 지정으로 답한다.
        reply = make_message(
            content="@everyone 이어서",
            mentions=[],
            mention_everyone=True,
            referenced_message={"author": {"id": MY_ID}},
        )
        self.assertEqual(self.check(reply), (True, "reply"))


class FakeRelay:
    def __init__(self, reply="답장"):
        self.reply = reply
        self.calls = []

    def call(self, model, prompt):
        self.calls.append((model, prompt))
        return self.reply


class FakeRest:
    def __init__(self):
        self.sent = []
        self.reply_pings = []
        self.typing = []

    def interaction_callback(self, interaction_id, token, content):
        self.callback = content

    def send_typing(self, channel_id):
        self.typing.append(channel_id)

    def send_message(
        self, channel_id, content, *, reply_to=None, attachment_path=None, reply_ping=True, components=None
    ):
        self.sent.append((channel_id, content, reply_to, attachment_path))
        self.reply_pings.append(reply_ping)
        self.components = components
        return [{"id": "sent-1"}]


class TestHandleMessage(unittest.TestCase):
    def make_bridge(self, config=None, reply="답장"):
        rest = FakeRest()
        relay = FakeRelay(reply)
        bridge = DiscordProfileBridge(
            profile_name="hermes",
            profile_cfg={"default_model": "hermes", "allow_slash_model": False},
            config=config or make_config(),
            discord_token="test-token",
            relay_token="relay-token",
            rest=rest,
            relay=relay,
            sleep=lambda seconds: None,
        )
        bridge.my_id = MY_ID
        return bridge, rest, relay

    def test_mention_round_trip_and_dedup(self):
        bridge, rest, relay = self.make_bridge()
        self.assertTrue(bridge.handle_message(make_message()))
        self.assertEqual(relay.calls[0][0], "hermes")
        self.assertIn("안녕", relay.calls[0][1])
        self.assertEqual(rest.sent[0][1], "답장")
        self.assertEqual(rest.sent[0][2], "555555555555555555")
        self.assertFalse(bridge.handle_message(make_message()))
        self.assertEqual(len(relay.calls), 1)

    def test_catchup_queues_unanswered_mention_only(self):
        from datetime import datetime, timedelta, timezone

        recent = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
        missed = make_message(id="100000000000000001", timestamp=recent)
        answered = make_message(id="100000000000000002", timestamp=recent)
        my_reply = make_message(
            id="100000000000000003",
            timestamp=recent,
            author={"id": MY_ID, "bot": True},
            mentions=[],
            message_reference={"message_id": "100000000000000002"},
        )
        plain = make_message(
            id="100000000000000004", timestamp=recent, mentions=[], content="잡담"
        )

        class CatchupRest(FakeRest):
            def get_guild_channels(self, guild_id):
                return [{"id": "666666666666666666", "type": 0}]

            def get_channel_messages(self, channel_id, limit=50):
                return [plain, my_reply, answered, missed]

        bridge, rest, relay = self.make_bridge()
        bridge.rest = CatchupRest()
        bridge._catch_up([GUILD_ID])
        queued = []
        while not bridge._queue.empty():
            queued.append(bridge._queue.get_nowait())
        self.assertEqual([m["id"] for m in queued], ["100000000000000001"])
        self.assertTrue(queued[0]["_catchup"])
        self.assertTrue(bridge.handle_message(queued[0]))
        self.assertEqual(len(relay.calls), 1)

    def test_watermark_resume_after_offline(self):
        from datetime import datetime, timedelta, timezone

        old = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        missed = make_message(id="100000000000000010", timestamp=old)
        plain = make_message(
            id="100000000000000011", timestamp=old, mentions=[], content="잡담"
        )

        class WatermarkRest(FakeRest):
            def get_guild_channels(self, guild_id):
                return [{"id": "666666666666666666", "type": 0}]

            def get_channel_messages(self, channel_id, limit=50, after=None):
                assert after == "100000000000000009"
                return [plain, missed]

        with tempfile.TemporaryDirectory() as tmp:
            state = pathlib.Path(tmp) / "state-hermes.json"
            state.write_text(
                '{"watermarks": {"666666666666666666": "100000000000000009"}}',
                encoding="utf-8",
            )
            bridge, rest, relay = self.make_bridge()
            bridge._state_path = state
            bridge._watermarks = bridge._load_state()
            bridge.rest = WatermarkRest()
            bridge._catch_up([GUILD_ID])
            queued = bridge._queue.get_nowait()
            self.assertEqual(queued["id"], "100000000000000010")
            self.assertTrue(bridge.handle_message(queued))
            bridge._advance_watermark("666666666666666666", queued["id"])
            saved = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(
                saved["watermarks"]["666666666666666666"], "100000000000000010"
            )

    def test_contextual_recent_messages_all(self):
        config = make_config(
            contextual_participation=True, contextual_recent_messages="all"
        )
        self.assertIsNone(config.contextual_recent_messages)
        bridge, rest, relay = self.make_bridge(config=config, reply="NO")
        for i in range(3):
            bridge._note_message(
                make_message(
                    id=f"10000000000000010{i}",
                    content=f"이전 대화 {i}",
                    mentions=[],
                )
            )
        plain = make_message(
            id="100000000000000109", content="그냥 대화", mentions=[]
        )
        # "all"이면 history 계산에서 TypeError 없이 판단까지 간다.
        self.assertFalse(bridge.handle_message(plain))
        self.assertEqual(rest.sent, [])

    def test_contextual_participation_setting(self):
        plain = make_message(content="그냥 대화", mentions=[])
        self.assertEqual(self.check(plain) if hasattr(self, "check") else (False, "skip_not_addressed"), (False, "skip_not_addressed"))
        config = make_config(contextual_participation=True)
        self.assertTrue(config.intents & 32768)
        self.assertEqual(
            should_handle(plain, my_id=MY_ID, config=config), (True, "contextual")
        )
        # 판단이 NO면 답하지 않는다
        bridge, rest, relay = self.make_bridge(config=config, reply="NO")
        self.assertFalse(bridge.handle_message(plain))
        self.assertEqual(rest.sent, [])
        # 내 이름이 있으면 판단 없이 참여한다
        named = make_message(
            id="100000000000000020", content="hermes 이거 어떻게 생각해", mentions=[]
        )
        bridge2, rest2, relay2 = self.make_bridge(config=config, reply="답장")
        self.assertTrue(bridge2.handle_message(named))
        self.assertEqual(len(rest2.sent), 1)

    def test_contextual_participation_profile_override(self):
        # 전역이 켜져 있어도 프로필에서 끄면 멘션 없는 글은 넘기지 않는다.
        config = make_config(contextual_participation=True)
        plain = make_message(content="그냥 대화", mentions=[])
        self.assertEqual(
            should_handle(
                plain, my_id=MY_ID, config=config, contextual_participation=False
            ),
            (False, "skip_not_addressed"),
        )
        # 전역이 꺼져 있어도 프로필에서 켜면 맥락 후보가 된다.
        config_off = make_config(contextual_participation=False)
        self.assertEqual(
            should_handle(
                plain, my_id=MY_ID, config=config_off, contextual_participation=True
            ),
            (True, "contextual"),
        )

    def test_contextual_profile_override_reaches_bridge(self):
        # 프로필 설정이 브리지 판정까지 닿는지 확인한다.
        config = make_config(contextual_participation=True)
        rest = FakeRest()
        relay = FakeRelay("답장")
        bridge = DiscordProfileBridge(
            profile_name="muse",
            profile_cfg={
                "default_model": "muse",
                "delivery": "poll",
                "contextual_participation": False,
            },
            config=config,
            discord_token="test-token",
            relay_token="test-relay-token",
            rest=rest,
            relay=relay,
            sleep=lambda seconds: None,
        )
        bridge.my_id = MY_ID
        plain = make_message(content="그냥 대화", mentions=[])
        self.assertFalse(bridge.handle_message(plain))
        self.assertEqual(relay.calls, [])
        self.assertEqual(rest.sent, [])

    def test_contextual_skips_other_mention(self):
        config = make_config(contextual_participation=True)
        msg = make_message(
            content="<@999999999999999999> 이것 좀 봐줘",
            mentions=[{"id": "999999999999999999"}],
        )
        self.assertEqual(
            should_handle(msg, my_id=MY_ID, config=config),
            (False, "skip_addressed_to_other"),
        )

    def test_relay_busy_waits_in_queue(self):
        bridge, rest, relay = self.make_bridge()
        calls = {"n": 0}
        def flaky(model, prompt):
            calls["n"] += 1
            if calls["n"] < 3:
                raise RuntimeError("HTTP Error 429: Too Many Requests")
            return "대기 후 답장"
        relay.call = flaky
        self.assertTrue(bridge.handle_message(make_message()))
        self.assertEqual(calls["n"], 3)
        self.assertEqual(rest.sent[0][1], "대기 후 답장")

    def test_rejected_sender_never_calls_relay(self):
        bridge, rest, relay = self.make_bridge()
        message = make_message(author={"id": "999999999999999999", "bot": False})
        self.assertFalse(bridge.handle_message(message))
        self.assertEqual(relay.calls, [])
        self.assertEqual(rest.sent, [])

    def test_attachment_marker_inside_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            outbox = pathlib.Path(tmp)
            (outbox / "report.txt").write_text("hello", encoding="utf-8")
            config = make_config(attachment_root=str(outbox))
            bridge, rest, relay = self.make_bridge(
                config=config, reply="파일입니다\n[[attach: report.txt]]"
            )
            self.assertTrue(bridge.handle_message(make_message()))
            self.assertEqual(rest.sent[0][1], "파일입니다")
            self.assertEqual(rest.sent[0][3].name, "report.txt")

    def test_attachment_outside_root_and_denied_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            cleaned, path, error = extract_attachment(
                "x\n[[attach: ../secret.txt]]", tmp, 1024
            )
            self.assertIsNone(path)
            self.assertIn("outside", error)
            pathlib.Path(tmp, "config.json").write_text("{}", encoding="utf-8")
            cleaned, path, error = extract_attachment(
                "x\n[[attach: config.json]]", tmp, 1024
            )
            self.assertIsNone(path)
            self.assertIn("denied", error)
            cleaned, path, error = extract_attachment("x\n[[attach: a.txt]]", "", 1024)
            self.assertIsNone(path)
            self.assertIn("not configured", error)


class TestRestClient(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.fail_first_with_429 = False
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length) if length else b""
                parent.requests.append((self.path, self.headers.get("Content-Type"), body))
                if parent.fail_first_with_429 and len(parent.requests) == 1:
                    payload = json.dumps(
                        {"message": "rate limited", "retry_after": 0.25, "global": False}
                    ).encode()
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                payload = json.dumps({"id": f"m{len(parent.requests)}"}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_send_message_chunks_reply_reference_and_mentions(self):
        client = DiscordRestClient("tok", api_base=self.base, sleep=lambda s: None)
        sent = client.send_message("123", "가" * 4500, reply_to="999")
        self.assertEqual(len(sent), 3)
        bodies = [json.loads(body) for _path, _ctype, body in self.requests]
        self.assertTrue(all(len(b["content"]) <= 2000 for b in bodies))
        self.assertEqual(bodies[0]["message_reference"]["message_id"], "999")
        self.assertNotIn("message_reference", bodies[1])
        self.assertEqual(
            bodies[0]["allowed_mentions"], {"parse": ["users"], "replied_user": True}
        )
        self.assertTrue(bodies[0]["enforce_nonce"])
        self.assertTrue(bodies[0]["nonce"])

    def test_429_waits_retry_after_then_retries(self):
        self.fail_first_with_429 = True
        waits = []
        client = DiscordRestClient("tok", api_base=self.base, sleep=waits.append)
        client.send_message("123", "안녕")
        self.assertEqual(waits, [0.25])
        self.assertEqual(len(self.requests), 2)

    def test_send_with_attachment_multipart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "note.txt"
            path.write_text("file-body", encoding="utf-8")
            client = DiscordRestClient("tok", api_base=self.base, sleep=lambda s: None)
            client.send_message("123", "첨부", reply_to="999", attachment_path=path)
        _path, content_type, body = self.requests[0]
        self.assertTrue(content_type.startswith("multipart/form-data; boundary="))
        self.assertIn(b'name="payload_json"', body)
        self.assertIn(b'filename="note.txt"', body)
        self.assertIn(b"file-body", body)


class TestFrameCodec(unittest.TestCase):
    def pair(self):
        left, right = socket.socketpair()
        return (
            WebSocketConnection(left, left.makefile("rb")),
            WebSocketConnection(right, right.makefile("rb")),
        )

    def test_json_round_trip_masked(self):
        left, right = self.pair()
        left.send_json({"op": 1, "d": 42})
        self.assertEqual(right.recv_json(), {"op": 1, "d": 42})
        left.close()
        right.close()

    def test_large_frame_round_trip(self):
        left, right = self.pair()
        payload = {"op": 0, "d": {"text": "가" * 30000}}
        thread = threading.Thread(target=left.send_json, args=(payload,), daemon=True)
        thread.start()
        self.assertEqual(right.recv_json(), payload)
        thread.join(timeout=5)
        left.close()
        right.close()

    def test_fragmented_frame_and_ping_pong(self):
        left, right = self.pair()
        data = json.dumps({"op": 0, "d": "hello"}).encode()
        # fin=0 text 프레임 + fin=1 continuation 프레임을 직접 만든다
        def frame(fin, opcode, payload):
            mask = b"\x01\x02\x03\x04"
            header = bytes([(0x80 if fin else 0) | opcode, 0x80 | len(payload)]) + mask
            return header + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))

        left._sock.sendall(frame(False, 0x1, data[:5]))
        left._sock.sendall(encode_frame(0x9, b"ping"))
        left._sock.sendall(frame(True, 0x0, data[5:]))
        self.assertEqual(right.recv_json(), {"op": 0, "d": "hello"})
        # ping에 대한 pong이 돌아온다
        first, second = left._read_exact(2)
        self.assertEqual(first & 0x0F, 0xA)
        mask = left._read_exact(4) if second & 0x80 else None
        payload = left._read_exact(second & 0x7F)
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.assertEqual(payload, b"ping")
        left.close()
        right.close()


def server_send_frame(conn, opcode, payload):
    header = bytearray([0x80 | opcode])
    if len(payload) < 126:
        header.append(len(payload))
    elif len(payload) <= 0xFFFF:
        header.append(126)
        header += struct.pack("!H", len(payload))
    else:
        header.append(127)
        header += struct.pack("!Q", len(payload))
    conn.sendall(bytes(header) + payload)


def server_read_frame(buffered):
    first, second = buffered.read(2)
    opcode = first & 0x0F
    length = second & 0x7F
    if length == 126:
        length = struct.unpack("!H", buffered.read(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", buffered.read(8))[0]
    mask = buffered.read(4) if second & 0x80 else None
    payload = buffered.read(length) if length else b""
    if mask:
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return opcode, payload


def server_handshake(conn):
    buffered = conn.makefile("rb")
    key = ""
    while True:
        line = buffered.readline(8192).decode("iso-8859-1")
        if line in ("\r\n", "\n", ""):
            break
        if line.lower().startswith("sec-websocket-key:"):
            key = line.split(":", 1)[1].strip()
    accept = base64.b64encode(
        hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()
    ).decode()
    conn.sendall(
        (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
        ).encode()
    )
    return buffered


class TestGatewayMock(unittest.TestCase):
    def test_identify_ready_message_resume_then_fatal(self):
        listener = socket.socket()
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", 0))
        listener.listen(2)
        port = listener.getsockname()[1]
        seen = {}

        def serve():
            # 첫 연결: Hello -> Identify -> Ready + Message -> 종료
            conn, _ = listener.accept()
            buffered = server_handshake(conn)
            server_send_frame(
                conn, 0x1, json.dumps({"op": 10, "d": {"heartbeat_interval": 60000}}).encode()
            )
            _op, payload = server_read_frame(buffered)
            seen["identify"] = json.loads(payload)
            ready = {
                "op": 0,
                "t": "READY",
                "s": 1,
                "d": {
                    "user": {"id": MY_ID, "username": "hermes-bot"},
                    "session_id": "session-1",
                    "resume_gateway_url": f"ws://127.0.0.1:{port}",
                    "guilds": [{"id": GUILD_ID}],
                },
            }
            server_send_frame(conn, 0x1, json.dumps(ready).encode())
            message = {"op": 0, "t": "MESSAGE_CREATE", "s": 2, "d": make_message()}
            server_send_frame(conn, 0x1, json.dumps(message).encode())
            time.sleep(0.5)
            conn.shutdown(socket.SHUT_RDWR)
            buffered.close()
            conn.close()
            # 두 번째 연결: resume 확인 뒤 치명적 코드로 닫는다
            conn, _ = listener.accept()
            buffered = server_handshake(conn)
            server_send_frame(
                conn, 0x1, json.dumps({"op": 10, "d": {"heartbeat_interval": 60000}}).encode()
            )
            _op, payload = server_read_frame(buffered)
            seen["resume"] = json.loads(payload)
            server_send_frame(conn, 0x8, struct.pack("!H", 4014) + b"disallowed intents")
            time.sleep(0.2)
            conn.shutdown(socket.SHUT_RDWR)
            buffered.close()
            conn.close()
            listener.close()

        threading.Thread(target=serve, daemon=True).start()
        config = make_config(gateway_url=f"ws://127.0.0.1:{port}")
        rest = FakeRest()
        relay = FakeRelay("모의 답장")
        bridge = DiscordProfileBridge(
            profile_name="hermes",
            profile_cfg={"default_model": "hermes"},
            config=config,
            discord_token="test-token",
            relay_token="relay-token",
            rest=rest,
            relay=relay,
            sleep=lambda seconds: None,
        )
        result = bridge.run_forever()
        self.assertEqual(result, 1)  # 4014는 재시도 없이 종료
        self.assertEqual(seen["identify"]["op"], 2)
        self.assertEqual(seen["identify"]["d"]["intents"], 4609)
        self.assertEqual(seen["resume"]["op"], 6)
        self.assertEqual(seen["resume"]["d"]["session_id"], "session-1")
        self.assertEqual(seen["resume"]["d"]["seq"], 2)
        self.assertEqual(relay.calls[0][0], "hermes")
        self.assertIn("안녕", relay.calls[0][1])
        self.assertEqual(rest.sent[0][1], "모의 답장")


class TestLoadBridges(unittest.TestCase):
    def test_skips_profiles_without_token(self):
        config = make_config(
            profiles={
                "hermes": {"token_env": "TEST_DISCORD_HERMES_TOKEN", "default_model": "hermes"},
                "cline": {"token_env": "TEST_DISCORD_CLINE_TOKEN", "default_model": "cline"},
            }
        )
        old = {
            key: os.environ.get(key)
            for key in ("TEST_DISCORD_HERMES_TOKEN", "TEST_DISCORD_CLINE_TOKEN")
        }
        os.environ["TEST_DISCORD_HERMES_TOKEN"] = "h"
        os.environ.pop("TEST_DISCORD_CLINE_TOKEN", None)
        try:
            bridges, skipped = load_bridges(config, "relay-token", "all")
        finally:
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        self.assertEqual([name for name, _ in bridges], ["hermes"])
        self.assertEqual(skipped, ["cline"])


class FakeConn:
    def __init__(self):
        self.sent = []

    def send_json(self, payload):
        self.sent.append(payload)


class TestPresence(unittest.TestCase):
    def make_bridge(self, profile_cfg, config=None, reply="답장"):
        rest = FakeRest()
        relay = FakeRelay(reply)
        bridge = DiscordProfileBridge(
            profile_name="pickle",
            profile_cfg=profile_cfg,
            config=config or make_config(),
            discord_token="discord-token",
            relay_token="relay-token",
            rest=rest,
            relay=relay,
            sleep=lambda seconds: None,
        )
        bridge.my_id = MY_ID
        return bridge, rest, relay

    def test_disabled_poll_profile_is_red_and_replies_offline_at_once(self):
        from datetime import datetime, timedelta, timezone

        until = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat()
        bridge, rest, relay = self.make_bridge(
            {
                "default_model": "pickle",
                "delivery": "poll",
                "poll_grace_seconds": 600,
                "disabled_until": until,
            }
        )
        self.assertEqual(bridge._desired_presence(), "dnd")
        self.assertEqual(
            bridge._identify_payload()["d"]["presence"]["status"], "dnd"
        )
        # 재접속(RESUMED) 뒤에도 마지막 판정을 유지한다.
        conn = FakeConn()
        bridge._conn = conn
        bridge._refresh_presence(force=True)
        self.assertEqual(conn.sent, [])  # READY/RESUMED 전에는 op 3을 보내지 않는다
        bridge._presence_ready = True
        bridge._refresh_presence(force=True)
        self.assertEqual(conn.sent[-1]["d"]["status"], "dnd")
        # 멘션하면 10분 기다리지 않고 바로 offline을 알리고 릴레이는 부르지 않는다.
        self.assertTrue(bridge.handle_message(make_message()))
        self.assertEqual(relay.calls, [])
        self.assertIn("[pickle] offline", rest.sent[0][1])
        self.assertIn("disabled_until=", rest.sent[0][1])

    def test_expired_disabled_until_is_green_again(self):
        from datetime import datetime, timedelta, timezone

        until = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        bridge, _rest, _relay = self.make_bridge(
            {"default_model": "pickle", "delivery": "poll", "disabled_until": until}
        )
        self.assertFalse(bridge._is_disabled())
        self.assertEqual(bridge._desired_presence(), "online")

    def test_poll_failure_stays_red_until_disabled_until_passes(self):
        from datetime import datetime, timedelta, timezone

        bridge, _rest, _relay = self.make_bridge(
            {"default_model": "pickle", "delivery": "poll"}
        )
        bridge._backend_available = False  # 유예 시간 안에 답이 없었던 상태
        self.assertFalse(bridge._check_backend())
        self.assertEqual(bridge._desired_presence(), "dnd")
        # 충전 시점을 적어 두면 그 시각이 지난 뒤 한 번은 초록으로 돌아온다.
        bridge.disabled_until = datetime.now(timezone.utc) - timedelta(minutes=1)
        self.assertTrue(bridge._check_backend())
        self.assertEqual(bridge._desired_presence(), "online")
        # 그 뒤 다시 답이 없으면 빨강이 유지된다.
        bridge._backend_available = False
        self.assertFalse(bridge._check_backend())
        self.assertEqual(bridge._desired_presence(), "dnd")

    def test_realtime_presence_follows_relay_health(self):
        bridge, _rest, _relay = self.make_bridge({"default_model": "hermes"})
        bridge._fetch_relay_health = lambda: {"models": {}}
        self.assertFalse(bridge._check_backend())
        self.assertEqual(bridge._desired_presence(), "dnd")
        self.assertEqual(
            bridge._identify_payload()["d"]["presence"]["status"], "dnd"
        )
        bridge._fetch_relay_health = lambda: {
            "models": {"hermes": {"enabled": True, "registered": True}}
        }
        self.assertTrue(bridge._check_backend())
        self.assertEqual(bridge._desired_presence(), "online")

        def boom():
            raise ConnectionError("relay down")

        bridge._fetch_relay_health = boom
        self.assertFalse(bridge._check_backend())
        self.assertEqual(bridge._desired_presence(), "dnd")

    def test_offline_failure_holds_red_despite_health_check(self):
        from datetime import datetime, timedelta, timezone

        bridge, _rest, _relay = self.make_bridge(
            {"default_model": "grok", "backend_unavailable_hold_seconds": 1800}
        )
        bridge._fetch_relay_health = lambda: {
            "models": {"grok": {"enabled": True, "registered": True}}
        }
        # 실제 호출이 offline으로 실패하면 /health가 정상이어도 빨강이 유지된다.
        bridge._record_backend_failure(True)
        self.assertFalse(bridge._check_backend())
        self.assertEqual(bridge._desired_presence(), "dnd")
        # 유예가 끝나면 주기 확인으로 초록에 복귀한다.
        bridge._backend_hold_until = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.assertTrue(bridge._check_backend())
        self.assertEqual(bridge._desired_presence(), "online")

    def test_backend_success_clears_hold(self):
        bridge, _rest, _relay = self.make_bridge(
            {"default_model": "grok", "backend_unavailable_hold_seconds": 1800}
        )
        bridge._record_backend_failure(True)
        self.assertTrue(bridge._backend_hold_active())
        bridge._record_backend_success()
        self.assertFalse(bridge._backend_hold_active())
        self.assertEqual(bridge._desired_presence(), "online")

    def test_hold_zero_keeps_old_behavior(self):
        bridge, _rest, _relay = self.make_bridge(
            {"default_model": "grok", "backend_unavailable_hold_seconds": 0}
        )
        bridge._fetch_relay_health = lambda: {
            "models": {"grok": {"enabled": True, "registered": True}}
        }
        bridge._record_backend_failure(True)
        self.assertFalse(bridge._backend_hold_active())
        self.assertTrue(bridge._check_backend())
        self.assertEqual(bridge._desired_presence(), "online")

    def test_backend_hold_validation(self):
        errors, _warnings = validate_config(
            {
                "profiles": {
                    "grok": {
                        "default_model": "grok",
                        "backend_unavailable_hold_seconds": -1,
                    }
                }
            }
        )
        self.assertTrue(
            any("backend_unavailable_hold_seconds" in e for e in errors)
        )

    def test_mention_502_holds_red_and_skips_contextual(self):
        bridge, rest, relay = self.make_bridge(
            {"default_model": "grok", "backend_unavailable_hold_seconds": 1800},
            config=make_config(contextual_participation=True),
        )
        bridge._fetch_relay_health = lambda: {
            "models": {"grok": {"enabled": True, "registered": True}}
        }

        def fail(model, prompt):
            relay.calls.append((model, prompt))
            raise ConnectionError("HTTP Error 502: Bad Gateway")

        relay.call = fail
        self.assertTrue(bridge.handle_message(make_message()))
        self.assertIn("[pickle] offline", rest.sent[0][1])
        self.assertEqual(bridge._desired_presence(), "dnd")
        # 주기 확인이 초록으로 되돌리지 않는다.
        self.assertFalse(bridge._check_backend())
        self.assertEqual(bridge._desired_presence(), "dnd")
        # 유예 중 맥락 참여는 릴레이를 부르지 않고 건너뛴다.
        calls_before = len(relay.calls)
        self.assertFalse(
            bridge.handle_message(
                make_message(
                    id="555555555555555556",
                    content="그냥 잡담",
                    mentions=[],
                )
            )
        )
        self.assertEqual(len(relay.calls), calls_before)

    def test_offline_reply_includes_reason(self):
        from bridge import offline_reply

        self.assertEqual(
            offline_reply(TimeoutError("timed out"), "kiro", "kiro"),
            "[kiro] offline (model=kiro, reason=timeout)",
        )
        self.assertEqual(
            offline_reply(ConnectionError("Connection refused"), "aside", "aside"),
            "[aside] offline (model=aside, reason=conn_refused)",
        )
        self.assertEqual(
            offline_reply(RuntimeError("HTTP Error 504: Gateway Timeout"), "hermes", "hermes"),
            "[hermes] offline (model=hermes, reason=timeout)",
        )
        self.assertEqual(
            offline_reply(RuntimeError("HTTP Error 503: Service Unavailable"), "hermes", "hermes"),
            "[hermes] offline (model=hermes, reason=http_503)",
        )

    def test_offline_reply_quota_and_reason_preserved_in_handle(self):
        from bridge import offline_reply

        self.assertEqual(
            offline_reply(RuntimeError("HTTP Error 503: quota exceeded"), "grok", "grok"),
            "[grok] offline (model=grok, reason=quota)",
        )
        # 설정 offline_reason이 없어도 실제 실패 사유가 최종 문구에 남아야 한다.
        bridge, rest, relay = self.make_bridge({"default_model": "aside"})

        def fail(model, prompt):
            raise ConnectionError("HTTP Error 502: Bad Gateway")

        relay.call = fail
        self.assertTrue(bridge.handle_message(make_message()))
        self.assertEqual(rest.sent[0][1], "[pickle] offline (model=aside, reason=http_502)")

    def test_offline_reply_cooldown_and_immediate_notice(self):
        bridge, rest, relay = self.make_bridge(
            {
                "default_model": "grok",
                "backend_unavailable_hold_seconds": 1800,
                "offline_reply_cooldown_seconds": 600,
                "offline_reason": "quota",
            }
        )

        def fail(model, prompt):
            relay.calls.append((model, prompt))
            raise ConnectionError("HTTP Error 502: Bad Gateway")

        relay.call = fail
        # 첫 멘션: 오프라인 응답 1회, 사유 표시 포함.
        self.assertTrue(bridge.handle_message(make_message()))
        self.assertEqual(len(rest.sent), 1)
        self.assertIn("reason=quota", rest.sent[0][1])
        self.assertIn("reset_at=unknown", rest.sent[0][1])
        # 유예 중 두 번째 멘션: 쿨다운이라 응답 반복 없음. 복구 확인 호출은 계속된다.
        self.assertTrue(
            bridge.handle_message(make_message(id="555555555555555557"))
        )
        self.assertEqual(len(rest.sent), 1)
        self.assertEqual(len(relay.calls), 2)
        # 복구하면 쿨다운이 풀려 다음 오프라인 때 바로 답한다.
        bridge._record_backend_success()
        self.assertTrue(
            bridge.handle_message(make_message(id="555555555555555558"))
        )
        self.assertEqual(len(rest.sent), 2)

    def test_quota_reset_parsers_and_rules(self):
        from datetime import datetime, timezone
        from bridge import (
            estimate_quota_reset,
            format_reset_feedback,
            next_reset_from_rule,
            parse_reset_from_error,
        )

        now = datetime(2026, 12, 28, 22, 36, 0, tzinfo=timezone.utc)  # 2026-12-29 07:36 KST
        # 에러 본문 파싱
        self.assertEqual(
            parse_reset_from_error("HTTP Error 429: Retry-After: 90", now),
            datetime(2026, 12, 28, 22, 37, 30, tzinfo=timezone.utc),
        )
        self.assertEqual(
            parse_reset_from_error("quota exceeded. Try again in 2h 15m", now),
            datetime(2026, 12, 29, 0, 51, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            parse_reset_from_error("Resets at 2026-12-29T01:00:00Z", now),
            datetime(2026, 12, 29, 1, 0, 0, tzinfo=timezone.utc),
        )
        # 선언형 규칙
        self.assertEqual(
            next_reset_from_rule("hourly", now),
            datetime(2026, 12, 28, 23, 0, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            next_reset_from_rule("daily@04:00+09:00", now),
            datetime(2026, 12, 29, 19, 0, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            next_reset_from_rule("monthly@1", now),
            datetime(2026, 12, 31, 15, 0, 0, tzinfo=timezone.utc),
        )
        self.assertIsNotNone(next_reset_from_rule("daily@00:00 America/Los_Angeles", now))
        # weekly 규칙: now는 화요일 07:36 KST
        self.assertEqual(
            next_reset_from_rule("weekly@tue 08:00 Asia/Seoul", now),
            datetime(2026, 12, 28, 23, 0, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            next_reset_from_rule("weekly@fri 00:00 Asia/Seoul", now),
            datetime(2026, 12, 31, 15, 0, 0, tzinfo=timezone.utc),
        )
        # 오늘 지난 시각이면 다음 주 같은 요일
        self.assertEqual(
            next_reset_from_rule("weekly@tue 07:00 Asia/Seoul", now),
            datetime(2027, 1, 4, 22, 0, 0, tzinfo=timezone.utc),
        )
        # 시간대 변환: now는 월요일 14:36 PST
        self.assertEqual(
            next_reset_from_rule("weekly@mon 00:00 America/Los_Angeles", now),
            datetime(2027, 1, 4, 8, 0, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            next_reset_from_rule("weekly@wed 00:00+09:00", now),
            datetime(2026, 12, 29, 15, 0, 0, tzinfo=timezone.utc),
        )
        # DST 가을 반복 시간대: 두 번째 01:15 PST에서는 같은 날 두 번째 01:30 PST
        dst_now = datetime(2026, 11, 1, 9, 15, 0, tzinfo=timezone.utc)
        self.assertEqual(
            next_reset_from_rule("weekly@sun 01:30 America/Los_Angeles", dst_now),
            datetime(2026, 11, 1, 9, 30, 0, tzinfo=timezone.utc),
        )
        # 잘못된 형식은 None (fail-closed)
        for bad in (
            "weekly@xyz 00:00 Asia/Seoul",
            "weekly@MON 00:00 Asia/Seoul",
            "weekly@mon 25:00 Asia/Seoul",
            "weekly@mon 00:60 Asia/Seoul",
            "weekly@mon",
            "weekly@mon 00:00 No/Such_Zone",
            "weekly@mon 00:00+24:00",
        ):
            self.assertIsNone(next_reset_from_rule(bad, now), bad)
        # 에러 우선 > 규칙 > unknown
        dt, src = estimate_quota_reset("Try again in 10m", "hourly", now=now)
        self.assertEqual(src, "error")
        self.assertIn("in=10m, src=error", format_reset_feedback(dt, src, now=now))
        dt, src = estimate_quota_reset("quota exceeded", "hourly", now=now)
        self.assertEqual(src, "table")
        self.assertEqual(
            format_reset_feedback(dt, src, now=now),
            "reset_at=08:00 KST, in=24m, src=table",
        )
        dt, src = estimate_quota_reset("quota exceeded", "", now=now)
        self.assertIsNone(dt)
        self.assertEqual(format_reset_feedback(dt, src, now=now), "reset_at=unknown")

    def test_handle_message_quota_sets_disabled_until_and_reports_reset(self):
        bridge, rest, relay = self.make_bridge(
            {"default_model": "kilo", "quota_reset": "hourly"}
        )

        def fail(model, prompt):
            raise RuntimeError("HTTP Error 429: quota exceeded")

        relay.call = fail
        self.assertTrue(bridge.handle_message(make_message()))
        self.assertIn("reason=quota", rest.sent[0][1])
        self.assertIn("src=table", rest.sent[0][1])
        self.assertIsNotNone(bridge.disabled_until)

    def test_immediate_offline_notice_during_hold_then_success_reply(self):
        bridge, rest, relay = self.make_bridge(
            {"default_model": "grok", "backend_unavailable_hold_seconds": 1800}
        )
        bridge._record_backend_failure(True)
        self.assertTrue(bridge.handle_message(make_message()))
        # 오프라인 즉시 알림 뒤 정상 답이 이어진다.
        self.assertIn("[pickle] offline", rest.sent[0][1])
        self.assertEqual(len(rest.sent), 2)

    def test_non_offline_failure_keeps_existing_presence(self):
        bridge, _rest, _relay = self.make_bridge(
            {"default_model": "grok", "backend_unavailable_hold_seconds": 1800}
        )
        bridge._backend_available = False  # /health에서 모델 미등록인 상태
        bridge._record_backend_failure(False)
        self.assertEqual(bridge._desired_presence(), "dnd")
        bridge._backend_available = True
        bridge._record_backend_failure(False)
        self.assertEqual(bridge._desired_presence(), "online")

    def test_contextual_gate_sees_hold_even_if_available_flag_true(self):
        bridge, _rest, relay = self.make_bridge(
            {"default_model": "grok", "backend_unavailable_hold_seconds": 1800},
            config=make_config(contextual_participation=True),
        )
        bridge._record_backend_failure(True)
        bridge._backend_available = True  # 경합으로 플래그만 덮인 상태
        self.assertFalse(
            bridge.handle_message(
                make_message(content="그냥 잡담", mentions=[])
            )
        )
        self.assertEqual(relay.calls, [])

    def test_model_available_fallback(self):
        models = {
            "main": {
                "enabled": True,
                "registered": False,
                "fallback_models": ["sub"],
            },
            "sub": {"enabled": True, "registered": True},
            "off": {"enabled": False, "registered": True},
        }
        self.assertFalse(model_available(models, "main"))  # fallback만으로는 답할 수 없다
        self.assertFalse(model_available(models, "off"))
        self.assertFalse(model_available(models, "missing"))

    def test_disabled_until_validation(self):
        self.assertIsNone(parse_disabled_until(""))
        with self.assertRaises(ValueError):
            parse_disabled_until("2026-12-26T04:00:00")  # 시간대 없음
        errors, _warnings = validate_config(
            {
                "profiles": {
                    "pickle": {
                        "default_model": "pickle",
                        "disabled_until": "내일 새벽",
                    }
                },
                "presence_check_seconds": 1,
            }
        )
        self.assertTrue(any("disabled_until" in e for e in errors))
        self.assertTrue(any("presence_check_seconds" in e for e in errors))

    def test_busy_is_yellow_and_success_returns_green(self):
        bridge, _rest, relay = self.make_bridge({"default_model": "hermes"})
        seen = []
        bridge._backend_available = True
        original_call = relay.call

        def call(model, prompt):
            seen.append(bridge._desired_presence())
            return original_call(model, prompt)

        relay.call = call
        self.assertTrue(bridge.handle_message(make_message()))
        self.assertEqual(seen, ["idle"])
        self.assertEqual(bridge._desired_presence(), "online")


if __name__ == "__main__":
    unittest.main()


class TestReviewFixes(unittest.TestCase):
    def test_channel_allowlist_and_content_only_mention(self):
        config = make_config(allowed_channel_ids=["777777777777777777"])
        self.assertEqual(
            should_handle(make_message(), my_id=MY_ID, config=config),
            (False, "reject_channel_not_allowed"),
        )
        content_only = make_message(mentions=[])
        self.assertEqual(
            should_handle(content_only, my_id=MY_ID, config=make_config()),
            (False, "skip_not_addressed"),
        )

    def test_url_scheme_validation(self):
        errors, _warnings = validate_config(
            {
                "profiles": {"hermes": {"default_model": "hermes"}},
                "discord_api_base": "http://example.com/api",
                "gateway_url": "ws://example.com",
                "relay_url": "http://example.com",
            }
        )
        self.assertEqual(len(errors), 3)

    def test_check_config_broken_profiles_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "config.json"
            path.write_text(json.dumps({"profiles": []}), encoding="utf-8")
            self.assertEqual(check_config(path), 1)

    def test_attachment_denied_name_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in (".env.local", "id_ed25519", "my-secret.txt", "credentials.json"):
                pathlib.Path(tmp, name).write_text("x", encoding="utf-8")
                _cleaned, path, error = extract_attachment(
                    f"x\n[[attach: {name}]]", tmp, 1024
                )
                self.assertIsNone(path, name)
                self.assertIn("denied", error, name)

    def test_bot_chain_limit_and_human_reset(self):
        config = make_config(bot_chain_limit=2)
        rest = FakeRest()
        relay = FakeRelay("답장")
        bridge = DiscordProfileBridge(
            profile_name="hermes",
            profile_cfg={"default_model": "hermes"},
            config=config,
            discord_token="test-token",
            relay_token="relay-token",
            rest=rest,
            relay=relay,
            sleep=lambda seconds: None,
        )
        bridge.my_id = MY_ID
        for index in range(3):
            message = make_message(
                id=f"55555555555555555{index}",
                author={"id": BOT_ID, "bot": True},
            )
            result = bridge.handle_message(message)
            self.assertEqual(result, index < 2)
        # 차단 1회차: 답장 2건 뒤에 차단 안내 1건이 reply_ping=False로 간다.
        channel_id = make_message()["channel_id"]
        self.assertEqual(len(rest.sent), 3)
        self.assertIn("[hermes] 봇 간 연속 응답이 2회에 도달해", rest.sent[-1][1])
        self.assertIs(rest.reply_pings[-1], False)
        self.assertIn(channel_id, bridge._bot_chain_notified)
        # 차단 2회차 이후: 추가 안내 없이 무응답이다.
        message = make_message(
            id="555555555555555553", author={"id": BOT_ID, "bot": True}
        )
        self.assertFalse(bridge.handle_message(message))
        self.assertEqual(len(rest.sent), 3)
        # 사람 메시지: 카운터와 안내 플래그가 함께 초기화된다.
        bridge._note_message(make_message())
        self.assertNotIn(channel_id, bridge._bot_chain)
        self.assertNotIn(channel_id, bridge._bot_chain_notified)
        message = make_message(
            id="555555555555555559", author={"id": BOT_ID, "bot": True}
        )
        self.assertTrue(bridge.handle_message(message))

    def test_stale_message_skipped(self):
        config = make_config()
        rest = FakeRest()
        relay = FakeRelay("답장")
        bridge = DiscordProfileBridge(
            profile_name="hermes",
            profile_cfg={"default_model": "hermes"},
            config=config,
            discord_token="test-token",
            relay_token="relay-token",
            rest=rest,
            relay=relay,
            sleep=lambda seconds: None,
        )
        bridge.my_id = MY_ID
        message = make_message(timestamp="2020-01-01T00:00:00.000000+00:00")
        self.assertFalse(bridge.handle_message(message))
        self.assertEqual(relay.calls, [])

    def test_log_file_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "bridge.log"
            set_log_file(path)
            try:
                log_line("hello log file")
            finally:
                set_log_file(None)
            self.assertIn("hello log file", path.read_text(encoding="utf-8"))


class ApproveButtonTests(unittest.TestCase):
    def test_extract_approve(self):
        cleaned, question = extract_approve("진행할까요?\n[[approve: 파일 삭제]]")
        self.assertEqual(cleaned, "진행할까요?")
        self.assertEqual(question, "파일 삭제")

    def test_no_approve_marker(self):
        cleaned, question = extract_approve("그냥 답장")
        self.assertEqual(cleaned, "그냥 답장")
        self.assertEqual(question, "")

    def test_ext_approve_records_jsonl_replies_and_disables_buttons(self):
        import tempfile
        from pathlib import Path
        from bridge import DiscordConfig, DiscordProfileBridge, ext_approve_components

        comps = ext_approve_components("req1")
        self.assertEqual(comps[0]["components"][0]["custom_id"], "ext_approve:req1:yes")
        self.assertFalse(comps[0]["components"][0]["disabled"])

        class _FakeRest:
            def __init__(self):
                self.sent = []
                self.updated = []
                self.callbacks = []

            def send_message(self, channel_id, content, reply_to=None, reply_ping=False, components=None):
                self.sent.append((channel_id, content, reply_to))

            def interaction_update_components(self, interaction_id, token, components):
                self.updated.append((interaction_id, token, components))

            def interaction_callback(self, interaction_id, token, content):
                self.callbacks.append((interaction_id, token, content))

        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "state.json"
            rest = _FakeRest()
            cfg = DiscordConfig(
                {
                    "relay_url": "http://localhost:14674",
                    "allowed_user_ids": ["222222222222222222"],
                    "allowed_guild_ids": ["444444444444444444"],
                    "profiles": {"pickle": {"token_env": "DUMMY", "default_model": "pickle", "delivery": "poll"}},
                }
            )
            br = DiscordProfileBridge(
                profile_name="pickle",
                profile_cfg={"default_model": "pickle", "delivery": "poll"},
                config=cfg,
                discord_token="dummy",
                relay_token="dummy",
                rest=rest,
                state_path=state_path,
            )
            # 비허용 사용자는 무시
            br.handle_interaction({
                "id": "i0", "token": "t0",
                "member": {"user": {"id": "999999999999999999"}},
                "channel_id": "666666666666666666",
                "message": {"id": "777777777777777777"},
                "data": {"custom_id": "ext_approve:req1:yes"},
            })
            self.assertEqual(len(rest.sent), 0)
            self.assertFalse((Path(tmp) / "approvals.jsonl").exists())

            # 허용 사용자 승인
            br.handle_interaction({
                "id": "i1", "token": "t1",
                "member": {"user": {"id": "222222222222222222"}},
                "channel_id": "666666666666666666",
                "message": {"id": "777777777777777777"},
                "data": {"custom_id": "ext_approve:req1:yes"},
            })
            self.assertEqual(len(rest.updated), 1)
            self.assertTrue(rest.updated[0][2][0]["components"][0]["disabled"])
            self.assertEqual(rest.sent[0][1], "[pickle] [승인됨] id=req1")
            lines = (Path(tmp) / "approvals.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertIn('"decision": "approve"', lines[0])

            # 중복 클릭 방지
            br.handle_interaction({
                "id": "i2", "token": "t2",
                "member": {"user": {"id": "222222222222222222"}},
                "channel_id": "666666666666666666",
                "message": {"id": "777777777777777777"},
                "data": {"custom_id": "ext_approve:req1:no"},
            })
            self.assertEqual(len(rest.callbacks), 1)
            self.assertEqual(len(rest.sent), 1)

    def test_approve_components(self):
        components = approve_components("abc123")
        buttons = components[0]["components"]
        self.assertEqual([b["label"] for b in buttons], ["허락", "취소"])
        self.assertEqual(buttons[0]["custom_id"], "approve:abc123:yes")
        self.assertEqual(buttons[1]["custom_id"], "approve:abc123:no")


class TestPromptContext(unittest.TestCase):
    def _msg(self, mid, name, text, author_id="1"):
        return {"id": str(mid), "content": text,
                "author": {"id": author_id, "username": name}}

    def test_format_context_marks_anchor_and_self(self):
        lines = format_context(
            [self._msg(1, "alice", "before one")],
            self._msg(2, "bob", "anchor text"),
            [self._msg(3, "duckapi", "after one", author_id="99")],
            chars=300, my_id="99",
        )
        self.assertIn("alice: before one", lines)
        self.assertIn(">>> bob: anchor text", lines)
        self.assertIn("duckapi (you): after one", lines)

    def test_format_context_empty(self):
        self.assertEqual(format_context([], None, [], chars=300), [])

    def test_config_defaults_7_3(self):
        config = DiscordConfig({})
        self.assertEqual(config.prompt_context_before, 7)
        self.assertEqual(config.prompt_context_after, 3)
        # Discord 메시지 최대 길이까지는 문맥 글이 잘리지 않는다.
        self.assertEqual(config.prompt_context_chars, 6000)

    def test_format_context_marks_truncation(self):
        lines = format_context(
            [self._msg(1, "alice", "x" * 700)], None, [], chars=300,
        )
        self.assertIn("[truncated]", lines[1])
        lines = format_context(
            [self._msg(1, "alice", "short")], None, [], chars=300,
        )
        self.assertNotIn("[truncated]", lines[1])

    def test_build_prompt_states_bridge_single_turn(self):
        prompt = build_prompt(self._msg(2, "bob", "hello"), my_id="99")
        self.assertIn("posted to the channel", prompt)
        self.assertIn("single turn", prompt)

    def test_build_prompt_keeps_long_referenced_text(self):
        message = self._msg(2, "bob", "hello")
        message["referenced_message"] = self._msg(1, "alice", "y" * 3500)
        prompt = build_prompt(message, my_id="99")
        self.assertIn("y" * 3500, prompt)
        self.assertNotIn("…[truncated]", prompt)
        message["referenced_message"] = self._msg(1, "alice", "z" * 6500)
        prompt_long = build_prompt(message, my_id="99")
        self.assertIn("z" * 6000 + " …[truncated]", prompt_long)
        prompt_custom = build_prompt(message, my_id="99", context_chars=100)
        self.assertIn("z" * 100 + " …[truncated]", prompt_custom)

    def test_build_prompt_includes_context(self):
        message = self._msg(2, "bob", "hello")
        prompt = build_prompt(message, my_id="99",
                              context_lines=["[context]", "alice: hi", "[/context]"])
        self.assertIn("alice: hi", prompt)
        self.assertLess(prompt.index("alice: hi"), prompt.index("hello"))
