"""프로필 상태(워터마크·presence·백엔드 상태·오프라인 쿨다운).

기존 discord/bridge.py의 DiscordProfileBridge에서 분리한 믹스인이다.
bridge.py의 DiscordProfileBridge가 이 믹스인을 상속한다.
"""

from __future__ import annotations

import json
import sys
import threading
import urllib.request
from datetime import datetime, timedelta, timezone

from bridge_config import USER_AGENT, log_line, model_available
from bridge_recovery import estimate_quota_reset, format_reset_feedback


class BridgePresenceMixin:
    """상태 저장·접속 표시·백엔드 상태 점검·오프라인 응답 제한을 맡는다."""

    def _load_state(self) -> dict[str, str]:
        if not self._state_path or not self._state_path.is_file():
            return {}
        try:
            data = json.loads(self._state_path.read_text(encoding="utf-8"))
            return {
                str(channel): str(message_id)
                for channel, message_id in (data.get("watermarks") or {}).items()
                if str(message_id).isdigit()
            }
        except (OSError, ValueError, AttributeError) as exc:
            log_line(
                f"[{self.profile_name}] state load failed {type(exc).__name__}: {exc}",
                stream=sys.stderr,
            )
            return {}

    def _advance_watermark(self, channel_id: str, message_id: str) -> None:
        if not channel_id or not message_id.isdigit():
            return
        current = self._watermarks.get(channel_id, "0")
        if int(message_id) <= int(current):
            return
        self._watermarks[channel_id] = message_id
        if not self._state_path:
            return
        try:
            tmp = self._state_path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps({"watermarks": self._watermarks}, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(self._state_path)
        except OSError as exc:
            log_line(
                f"[{self.profile_name}] state save failed {type(exc).__name__}: {exc}",
                stream=sys.stderr,
            )

    def stop(self) -> None:
        """연결을 닫아 Gateway 루프를 깨우고 종료한다."""
        self._stop.set()
        if self._conn is not None:
            self._conn.close()

    def _note_message(self, message: dict) -> None:
        """사람 메시지가 끼면 그 채널의 봇 연쇄 카운터를 초기화한다."""
        author = message.get("author") or {}
        if not author.get("bot") and not message.get("webhook_id"):
            channel_id = str(message.get("channel_id") or "")
            self._bot_chain.pop(channel_id, None)
            self._bot_chain_notified.discard(channel_id)
        channel_id = str(message.get("channel_id") or "")
        if channel_id and message.get("content"):
            recent = self._recent.setdefault(channel_id, [])
            recent.append(message)
            limit = self.config.contextual_recent_messages
            if limit is not None:
                del recent[:-limit]

    def _has_bot_replied(self, channel_id: str, message_id: str) -> bool:
        try:
            recent = self.rest.get_channel_messages(channel_id, limit=50, after=message_id)
        except Exception as exc:
            log_line(
                f"[{self.profile_name}] poll grace check failed msg={message_id}: {exc}",
                stream=sys.stderr,
            )
            return False
        for item in recent or []:
            if not isinstance(item, dict):
                continue
            author = item.get("author") or {}
            if str(author.get("id") or "") == str(self.my_id) and not str(
                item.get("content") or ""
            ).startswith(f"[{self.profile_name}] offline"):
                return True
        return False

    def _schedule_poll_offline_check(self, channel_id: str, message_id: str, reply_text: str) -> None:
        def _wait_and_notify() -> None:
            try:
                if self._stop.wait(self.poll_grace_seconds):
                    return
                if self._has_bot_replied(channel_id, message_id):
                    log_line(
                        f"[{self.profile_name}] poll reply arrived within grace window msg={message_id}"
                    )
                    with self._presence_lock:
                        self.disabled_until = None
                        self._offline_reply_at.clear()
                    self._set_backend_available(True)
                    return
                with self._presence_lock:
                    self.disabled_until = None
                self._set_backend_available(False)
                if not self._should_send_offline(channel_id):
                    return
                try:
                    self.rest.send_message(channel_id, reply_text, reply_to=message_id)
                    self._mark_offline_reply(channel_id)
                except Exception as exc:
                    log_line(
                        f"[{self.profile_name}] poll deferred offline send failed msg={message_id}: {exc}",
                        stream=sys.stderr,
                    )
            finally:
                self._busy_end()

        threading.Thread(
            target=_wait_and_notify,
            name=f"{self.profile_name}-poll-grace-{message_id}",
            daemon=True,
        ).start()

    def _is_disabled(self, now: datetime | None = None) -> bool:
        until = self.disabled_until
        return bool(until and (now or datetime.now(timezone.utc)) < until)

    def _desired_presence(self) -> str:
        """초록 online(대기), 노랑 idle(작업 중), 빨강 dnd(답할 수 없음)."""
        if (
            self._is_disabled()
            or self._backend_hold_active()
            or self._backend_available is not True
        ):
            return "dnd"
        if self._busy_count > 0:
            return "idle"
        return "online"

    def _refresh_presence(self, *, force: bool = False) -> None:
        with self._presence_lock:
            status = self._desired_presence()
            if status == self._presence_status and not force:
                return
            self._presence_status = status
            self._presence_seq += 1
            seq = self._presence_seq
            conn = self._conn if self._presence_ready else None
            backend = self._backend_available
            until = self.disabled_until
        log_line(
            f"[{self.profile_name}] presence={status} "
            f"backend_available={backend} "
            f"disabled_until={until.isoformat() if until else '-'}"
        )
        if conn is None:
            return
        # 전송이 막혀도 상태 잠금을 쥐지 않는다. 캡처한 연결 객체에만 보내므로
        # 재연결된 새 연결의 Identify 전에 op 3이 나가지 않고, 세대 번호가
        # 뒤진 전송은 버려 최종 상태가 마지막 판정과 어긋나지 않는다.
        with self._presence_send_lock:
            if seq != self._presence_seq:
                return
            try:
                conn.send_json({"op": 3, "d": {"status": status, "since": None, "activities": [], "afk": False}})
            except Exception as exc:  # presence 전송 실패는 치명적이지 않으나 로그는 남김
                log_line(f"[{self.profile_name}] presence send failed: {exc}", stream=sys.stderr)

    def _set_backend_available(self, available: bool) -> None:
        with self._presence_lock:
            self._backend_available = available

    def _backend_hold_active(self, now: datetime | None = None) -> bool:
        until = self._backend_hold_until
        return bool(until and (now or datetime.now(timezone.utc)) < until)

    def _record_backend_success(self) -> None:
        with self._presence_lock:
            self._backend_hold_until = None
            self._backend_available = True
            self._offline_reply_at.clear()

    def _offline_text(
        self, model: str, extra: str = "", reason: str | None = None, exc_text: str = ""
    ) -> str:
        parts = [f"model={model}"]
        # 설정 사유가 우선이고, 없으면 실제 실패에서 분류한 사유를 쓴다.
        effective = self.offline_reason or reason
        if effective:
            parts.append(f"reason={effective}")
        if effective in ("quota", "rate_limited"):
            reset_at, src = estimate_quota_reset(exc_text, self.quota_reset)
            parts.append(format_reset_feedback(reset_at, src))
        if extra:
            parts.append(extra)
        return f"[{self.profile_name}] offline ({', '.join(parts)})"

    def _apply_quota_backoff(self, reset_at: datetime | None) -> None:
        if reset_at is None:
            return
        with self._presence_lock:
            if self.disabled_until is None or reset_at > self.disabled_until:
                self.disabled_until = reset_at

    def _should_send_offline(self, channel_id: str) -> bool:
        """쿨다운 안이면 False. 기록은 전송 성공 뒤 _mark_offline_reply가 한다."""
        if self.offline_reply_cooldown_seconds <= 0:
            return True
        now = datetime.now(timezone.utc)
        with self._presence_lock:
            last = self._offline_reply_at.get(channel_id)
            return not (
                last
                and (now - last).total_seconds() < self.offline_reply_cooldown_seconds
            )

    def _mark_offline_reply(self, channel_id: str) -> None:
        with self._presence_lock:
            self._offline_reply_at[channel_id] = datetime.now(timezone.utc)

    def _record_backend_failure(self, offline: bool) -> None:
        # 등록 여부로 알 수 없는 고장(인증 만료·사용량 소진 등)은 실제 호출이
        # 실패해야 드러난다. 그 판정을 유예 시간 동안 유지해 주기 확인(/health)이
        # 초록으로 되돌리지 않게 한다. 멘션 호출 자체는 유예 중에도 시도된다.
        with self._presence_lock:
            if offline and self.backend_unavailable_hold_seconds > 0:
                self._backend_hold_until = datetime.now(timezone.utc) + timedelta(
                    seconds=self.backend_unavailable_hold_seconds
                )
            # 성공했을 때만 유예가 풀린다. offline이 아닌 실패는 기존 판정을
            # 건드리지 않고, 유예 중이면 빨강을 유지한다.
            if offline or self._backend_hold_active():
                self._backend_available = False

    def _busy_start(self) -> None:
        with self._presence_lock:
            self._busy_count += 1
        self._refresh_presence()

    def _busy_end(self) -> None:
        with self._presence_lock:
            self._busy_count = max(0, self._busy_count - 1)
        self._refresh_presence()

    def _fetch_relay_health(self) -> dict:
        request = urllib.request.Request(
            f"{self.config.relay_url.rstrip('/')}/health",
            headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    def _check_backend(self) -> bool:
        """백엔드가 지금 답할 수 있는지 확인해 접속 상태에 반영한다."""
        if self.delivery == "poll":
            # 외부 에이전트는 릴레이에 모델이 없어 disabled_until과 마지막
            # 답장 성공 여부로만 판정한다. 유예 시간 안에 답이 없어 빨강이
            # 된 뒤에는 주기 확인이 임의로 초록으로 되돌리지 않는다.
            until = self.disabled_until
            if until and not self._is_disabled() and self._busy_count == 0:
                # 충전 시점이 지났으니 한 번은 다시 답할 수 있는 것으로 본다.
                # 유예 확인이 진행 중이면 그 판정을 먼저 받는다.
                with self._presence_lock:
                    if self.disabled_until is until:
                        self.disabled_until = None
                self._set_backend_available(True)
            self._refresh_presence()
            return not self._is_disabled() and self._backend_available is not False
        else:
            with self._presence_lock:
                if self._backend_hold_active():
                    self._backend_available = False
                    hold_active = True
                else:
                    self._backend_hold_until = None
                    hold_active = False
            if hold_active:
                self._refresh_presence()
                return False
            try:
                health = self._fetch_relay_health()
                available = model_available(
                    health.get("models") or {}, self.default_model
                )
            except Exception as exc:
                if self._backend_available is not False:
                    log_line(
                        f"[{self.profile_name}] relay health check failed "
                        f"{type(exc).__name__}: {exc}",
                        stream=sys.stderr,
                    )
                available = False
            with self._presence_lock:
                if self._backend_hold_active():
                    # 조회 중에 실제 호출이 실패해 유예가 잡혔으면 덮지 않는다.
                    available = False
                self._backend_available = available
            self._refresh_presence()
            return available
        self._set_backend_available(available)
        self._refresh_presence()
        return available

    def _presence_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._check_backend()
            except Exception as exc:
                log_line(
                    f"[{self.profile_name}] presence check failed "
                    f"{type(exc).__name__}: {exc}",
                    stream=sys.stderr,
                )
            wait = float(self.config.presence_check_seconds)
            for until in (self.disabled_until, self._backend_hold_until):
                if until and datetime.now(timezone.utc) < until:
                    # 충전·유예 만료 시점에 바로 풀리도록 그때까지만 기다린다.
                    remaining = (until - datetime.now(timezone.utc)).total_seconds()
                    wait = min(wait, max(1.0, remaining))
            if self._stop.wait(wait):
                return
