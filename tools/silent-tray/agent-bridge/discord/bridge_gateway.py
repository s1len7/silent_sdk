"""Gateway 연결·resume·catch-up·하트비트.

기존 discord/bridge.py의 DiscordProfileBridge에서 분리한 믹스인이다.
bridge.py의 DiscordProfileBridge가 이 믹스인을 상속한다.
"""

from __future__ import annotations

import random
import sys
import threading
from datetime import datetime, timezone

from bridge_config import FATAL_CLOSE_CODES, log_line
from bridge_messages import should_handle
from bridge_websocket import GatewayClosed, WebSocketConnection


class BridgeGatewayMixin:
    """Gateway에 붙어 재연결하며 이벤트를 받아 큐에 넣는다."""

    def _resolve_gateway_url(self) -> str:
        if self._gateway_url:
            base = self._gateway_url
        else:
            data = self.rest.get_gateway_bot()
            base = str(data.get("url") or "")
            if not base:
                raise ValueError("GET /gateway/bot returned no url")
            self._gateway_url = base
        separator = "&" if "?" in base else "?"
        if "v=" in base:
            return base
        return f"{base}{separator}v=10&encoding=json"

    def _identify_payload(self) -> dict:
        return {
            "op": 2,
            "d": {
                "token": self.discord_token,
                "intents": self.intents,
                "properties": {
                    "os": sys.platform,
                    "browser": "silent_sdk-discord",
                    "device": "silent_sdk-discord",
                },
                "presence": {
                    "status": self._desired_presence(),
                    "since": None,
                    "activities": [],
                    "afk": False,
                },
            },
        }

    def _resume_payload(self) -> dict:
        return {
            "op": 6,
            "d": {
                "token": self.discord_token,
                "session_id": self._session_id,
                "seq": self._seq,
            },
        }

    def run_forever(self) -> int:
        """Gateway에 붙어 재연결하며 돈다. 치명적 종료 코드면 1을 반환한다."""
        worker = threading.Thread(
            target=self._worker_loop, name=f"{self.profile_name}-worker", daemon=True
        )
        worker.start()
        threading.Thread(
            target=self._presence_loop,
            name=f"{self.profile_name}-presence",
            daemon=True,
        ).start()
        backoff = 1.0
        while not self._stop.is_set():
            try:
                ready = self._run_connection()
                if ready:
                    backoff = 1.0
            except GatewayClosed as exc:
                log_line(
                    f"[{self.profile_name}] gateway closed code={exc.code} {exc.reason}",
                    stream=sys.stderr,
                )
                if exc.code in FATAL_CLOSE_CODES:
                    log_line(
                        f"[{self.profile_name}] fatal close code {exc.code}; "
                        "check token and Developer Portal intents, not retrying",
                        stream=sys.stderr,
                    )
                    self._stop.set()
                    return 1
                if exc.code in (1000, 1001):
                    self._session_id = ""
                    self._resume_url = ""
                    self._seq = None
            except Exception as exc:  # 예상 밖 예외에도 프로필이 조용히 죽지 않게 재연결한다
                log_line(
                    f"[{self.profile_name}] gateway error {type(exc).__name__}: {exc}",
                    stream=sys.stderr,
                )
            if self._stop.is_set():
                break
            wait = min(backoff, 60.0) * random.uniform(0.5, 1.0)
            log_line(f"[{self.profile_name}] reconnecting in {wait:.1f}s")
            self._sleep(wait)
            backoff = min(backoff * 2, 60.0)
        return 0

    def _run_connection(self) -> bool:
        """연결 하나를 끝까지 처리한다. READY·RESUMED를 봤으면 True."""
        resume = bool(self._session_id and self._resume_url)
        if resume:
            base = self._resume_url
            separator = "&" if "?" in base else "?"
            url = base if "v=" in base else f"{base}{separator}v=10&encoding=json"
        else:
            url = self._resolve_gateway_url()
        conn = WebSocketConnection.connect(url)
        self._conn = conn
        self._presence_ready = False
        conn.set_timeout(30)  # Hello가 오지 않으면 매달리지 않고 재연결한다
        heartbeat_stop = threading.Event()
        ack_state = {"acked": True}
        saw_ready = False
        try:
            hello = conn.recv_json()
            if hello.get("op") != 10:
                raise GatewayClosed(None, f"expected Hello, got op={hello.get('op')}")
            interval_ms = int((hello.get("d") or {}).get("heartbeat_interval") or 41250)
            heartbeat = threading.Thread(
                target=self._heartbeat_loop,
                args=(conn, interval_ms, heartbeat_stop, ack_state),
                daemon=True,
            )
            heartbeat.start()
            conn.set_timeout(60)  # READY·RESUMED까지 마감 시간을 둔다
            conn.send_json(self._resume_payload() if resume else self._identify_payload())
            log_line(
                f"[{self.profile_name}] gateway {'resume' if resume else 'identify'} "
                f"intents={self.intents}"
            )
            while not self._stop.is_set():
                payload = conn.recv_json()
                if not isinstance(payload, dict):
                    raise GatewayClosed(None, "gateway payload is not an object")
                op = payload.get("op")
                if payload.get("s") is not None:
                    self._seq = int(payload["s"])
                if op == 11:  # Heartbeat ACK
                    ack_state["acked"] = True
                    continue
                if op == 1:  # 서버가 하트비트를 요청함
                    conn.send_json({"op": 1, "d": self._seq})
                    continue
                if op == 7:  # Reconnect: resume으로 다시 붙는다
                    raise GatewayClosed(4000, "reconnect requested")
                if op == 9:  # Invalid Session
                    if payload.get("d"):
                        raise GatewayClosed(4000, "invalid session, resumable")
                    self._session_id = ""
                    self._resume_url = ""
                    self._seq = None
                    self._sleep(random.uniform(1, 5))
                    raise GatewayClosed(4000, "invalid session, re-identify")
                if op != 0:
                    continue
                event = payload.get("t")
                data = payload.get("d") or {}
                if event == "READY":
                    saw_ready = True
                    conn.set_timeout(None)
                    user = data.get("user") or {}
                    self.my_id = str(user.get("id") or "")
                    self.my_username = str(user.get("username") or "")
                    self._session_id = str(data.get("session_id") or "")
                    self._resume_url = str(data.get("resume_gateway_url") or "")
                    log_line(
                        f"[{self.profile_name}] ready user={self.my_username} "
                        f"id={self.my_id} guilds={len(data.get('guilds') or [])}"
                    )
                    self._presence_ready = True
                    self._refresh_presence(force=True)
                    if self.config.catchup_hours > 0:
                        guild_ids = [
                            str(g.get("id") or "")
                            for g in (data.get("guilds") or [])
                            if str(g.get("id") or "") in self.config.allowed_guild_ids
                        ]
                        threading.Thread(
                            target=self._catch_up,
                            args=(guild_ids,),
                            name=f"{self.profile_name}-catchup",
                            daemon=True,
                        ).start()
                elif event == "RESUMED":
                    saw_ready = True
                    conn.set_timeout(None)
                    # 재접속했다고 백엔드가 살아난 것은 아니다. 마지막 판정을 유지한다.
                    self._presence_ready = True
                    self._refresh_presence(force=True)
                    log_line(f"[{self.profile_name}] resumed")
                elif event == "MESSAGE_CREATE":
                    self._enqueue(data)
                elif event == "INTERACTION_CREATE":
                    threading.Thread(
                        target=self.handle_interaction, args=(data,),
                        name=f"{self.profile_name}-interaction", daemon=True,
                    ).start()
            return saw_ready
        finally:
            heartbeat_stop.set()
            conn.close()
            if self._conn is conn:
                self._conn = None
                self._presence_ready = False

    def _catch_up(self, guild_ids: list[str]) -> None:
        """꺼져 있는 동안 온 멘션을 채널 기록에서 찾아 답한다.

        Gateway는 실시간 이벤트만 주므로, 시작할 때 허용 서버의 텍스트
        채널 최근 메시지를 읽어 아직 답하지 않은 멘션만 큐에 넣는다.
        이미 답한 메시지는 내 답글 참조로 가려낸다.
        """

        queued = 0
        for guild_id in guild_ids:
            try:
                channels = self.rest.get_guild_channels(guild_id)
            except Exception as exc:
                log_line(
                    f"[{self.profile_name}] catchup channel lookup failed "
                    f"guild={guild_id} {type(exc).__name__}: {exc}",
                    stream=sys.stderr,
                )
                continue
            for channel in channels:
                if channel.get("type") not in (0, 5):  # 텍스트·공지 채널만
                    continue
                channel_id = str(channel.get("id") or "")
                if (
                    self.config.allowed_channel_ids
                    and channel_id not in self.config.allowed_channel_ids
                ):
                    continue
                watermark = self._watermarks.get(channel_id)
                try:
                    if watermark:
                        messages = []
                        after = watermark
                        while True:
                            batch = self.rest.get_channel_messages(
                                channel_id, limit=100, after=after
                            )
                            if not batch:
                                break
                            # after 조회는 오래된 순이 아닐 수 있어 ID로 정렬한다
                            batch.sort(key=lambda m: int(m.get("id") or 0))
                            messages.extend(batch)
                            after = str(batch[-1].get("id") or after)
                            if len(batch) < 100:
                                break
                    else:
                        messages = self.rest.get_channel_messages(channel_id, limit=50)
                except Exception as exc:
                    log_line(
                        f"[{self.profile_name}] catchup message lookup failed "
                        f"channel={channel_id} {type(exc).__name__}: {exc}",
                        stream=sys.stderr,
                    )
                    continue
                answered = {
                    str((m.get("message_reference") or {}).get("message_id") or "")
                    for m in messages
                    if str((m.get("author") or {}).get("id") or "") == self.my_id
                }
                for message in reversed(messages):  # 오래된 것부터 답한다
                    # 맥락 판단용 최근 대화 버퍼를 기록으로 채운다
                    seeded = dict(message)
                    seeded.setdefault("channel_id", channel_id)
                    self._note_message(seeded)
                    message_id = str(message.get("id") or "")
                    if not message_id or message_id in answered:
                        continue
                    if message_id in self._seen_message_ids:
                        continue
                    timestamp = str(message.get("timestamp") or "")
                    try:
                        sent_at = datetime.fromisoformat(
                            timestamp.replace("Z", "+00:00")
                        )
                        age = (datetime.now(timezone.utc) - sent_at).total_seconds()
                    except ValueError:
                        continue
                    if not watermark and age > self.config.catchup_hours * 3600:
                        continue
                    message = dict(message)
                    message.setdefault("guild_id", guild_id)
                    handle, _reason = should_handle(
                        message,
                        my_id=self.my_id,
                        config=self.config,
                        my_role_ids=self._role_ids_for(message),
                        contextual_participation=self.contextual_participation,
                        respond_to_everyone=self.respond_to_everyone,
                    )
                    if not handle:
                        continue
                    message["_catchup"] = True
                    self._enqueue(message)
                    queued += 1
        if queued:
            log_line(f"[{self.profile_name}] catchup queued {queued} missed mention(s)")

    def _heartbeat_loop(self, conn, interval_ms, stop, ack_state) -> None:
        interval = max(interval_ms, 1000) / 1000.0
        if stop.wait(interval * random.uniform(0, 1)):
            return
        while not stop.is_set():
            if not ack_state["acked"]:
                log_line(
                    f"[{self.profile_name}] heartbeat ACK missing, closing to resume",
                    stream=sys.stderr,
                )
                conn.close()
                return
            ack_state["acked"] = False
            try:
                conn.send_json({"op": 1, "d": self._seq})
            except OSError:
                conn.close()  # 수신 스레드를 깨워 재연결하게 한다
                return
            if stop.wait(interval):
                return
