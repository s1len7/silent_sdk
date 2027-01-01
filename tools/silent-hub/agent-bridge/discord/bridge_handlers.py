"""메시지 처리·맥락 판정·릴레이 호출·워커 루프.

기존 discord/bridge.py의 DiscordProfileBridge에서 분리한 믹스인이다.
bridge.py의 DiscordProfileBridge가 이 믹스인을 상속한다.
"""

from __future__ import annotations

import queue
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

# 공통 모듈(bridge-client/relay_client.py)을 같은 저장소 안에서 불러온다
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bridge-client"))

from relay_client import parse_prompt  # noqa: E402

from bridge_config import log_line  # noqa: E402
from bridge_messages import (  # noqa: E402
    approve_components,
    build_prompt,
    extract_approve,
    extract_attachment,
    format_context,
    should_handle,
)
from bridge_recovery import (  # noqa: E402
    estimate_quota_reset,
    offline_reason_of,
    offline_reply,
)


class BridgeHandlerMixin:
    """들어온 메시지를 판정·프롬프트 구성·릴레이 호출·답장까지 처리한다."""

    def _enqueue(self, message: dict) -> None:
        """중복을 거르고 상한 있는 큐에 넣는다. 가득 차면 버리고 로그를 남긴다."""
        self._note_message(message)
        message_id = str(message.get("id") or "")
        if message_id and message_id in self._seen_message_ids:
            return
        try:
            self._queue.put_nowait(message)
        except queue.Full:
            log_line(
                f"[{self.profile_name}] queue full, dropping msg={message_id}",
                stream=sys.stderr,
            )

    def _relay_call_queued(self, model: str, prompt: str) -> str:
        """릴레이가 바쁘면(429) 기다렸다가 다시 시도한다."""
        waited = 0
        while True:
            try:
                return self.relay.call(model, prompt)
            except Exception as exc:
                busy = "quota" not in str(exc).lower() and (getattr(exc, "code", None) == 429 or "429" in str(exc) or (self.profile_name in self.config.offline_wait_profiles and getattr(exc, "code", None) in (404, 502, 503)))
                if not busy or waited >= self.config.relay_queue_max_wait_seconds:
                    raise
                log_line(
                    f"[{self.profile_name}] relay busy, queued "
                    f"waited={waited}s"
                )
                self._sleep(self.config.relay_queue_poll_seconds)
                waited += self.config.relay_queue_poll_seconds

    def _prompt_context_lines(self, message: dict) -> list[str]:
        """기준 글 앞 prompt_context_before개, 뒤 prompt_context_after개를 가져온다."""
        before_n = self.config.prompt_context_before
        after_n = self.config.prompt_context_after
        if before_n == 0 and after_n == 0:
            return []
        channel_id = str(message.get("channel_id") or "")
        referenced = message.get("referenced_message") or {}
        anchor = referenced if referenced.get("id") else message
        anchor_id = str(anchor.get("id") or "")
        if not channel_id or not anchor_id:
            return []
        try:
            before_msgs = (
                self.rest.get_channel_messages(channel_id, limit=before_n, before=anchor_id)
                if before_n else []
            )
            after_msgs = (
                self.rest.get_channel_messages(channel_id, limit=after_n, after=anchor_id)
                if after_n else []
            )
        except Exception as exc:
            log_line(
                f"[{self.profile_name}] context fetch error {type(exc).__name__}: {exc}",
                stream=sys.stderr,
            )
            return []
        # Discord는 최신순으로 돌려주므로 시간순으로 뒤집는다.
        before_msgs = sorted(before_msgs or [], key=lambda m: int(m.get("id") or 0))
        after_msgs = sorted(after_msgs or [], key=lambda m: int(m.get("id") or 0))
        return format_context(
            before_msgs, anchor, after_msgs,
            chars=self.config.prompt_context_chars, my_id=self.my_id,
        )

    def _should_join_contextually(self, message: dict) -> bool:
        """멘션 없는 글에 맥락상 참여할지 판단한다.

        내 이름이 글에 있으면 바로 참여하고, 아니면 최근 대화 맥락을
        에이전트에게 보여 주고 참여 여부만 YES/NO로 묻는다.
        """
        content = str(message.get("content") or "")
        names = {self.profile_name.lower(), self.my_username.lower()}
        lowered = content.lower()
        if any(name and name in lowered for name in names):
            return True
        # 다른 에이전트 이름을 부른 글이면 그쪽 차례다.
        other_names = {
            str(name).lower()
            for name in (self.config.profiles or {})
            if str(name).lower() not in names
        }
        if any(name and name in lowered for name in other_names):
            return False
        channel_id = str(message.get("channel_id") or "")
        if len(self._recent.get(channel_id, [])) < 2 and channel_id:
            try:
                for item in reversed(
                    self.rest.get_channel_messages(
                        channel_id,
                        # "all"(None)이면 Discord API 최대치 100개까지 읽는다.
                        limit=self.config.contextual_recent_messages or 100,
                    )
                ):
                    seeded = dict(item)
                    seeded.setdefault("channel_id", channel_id)
                    self._note_message(seeded)
            except Exception as exc:  # 히스토리 시딩 실패 시 빈 히스토리로 진행, 단 로그는 남김
                log_line(f"[{self.profile_name}] history seed failed: {exc}", stream=sys.stderr)
        history = []
        # "all"(None)이면 개수 제한 없이 최근 기록 전체를 본다.
        recent_limit = self.config.contextual_recent_messages
        history_limit = None if recent_limit is None else max(0, recent_limit - 1)
        recent_items = self._recent.get(channel_id, [])
        if history_limit is None:
            history_items = recent_items
        elif history_limit:
            history_items = recent_items[-history_limit:]
        else:
            history_items = []
        for item in history_items:
            if str(item.get("id") or "") == str(message.get("id") or ""):
                continue
            author = (item.get("author") or {}).get("username") or "?"
            history.append(
                f"{author}: "
                f"{str(item.get('content') or '')[: self.config.contextual_history_chars]}"
            )
        author = (message.get("author") or {}).get("username") or "?"
        criteria = self.config.contextual_judge_criteria or (
            "Join if the latest message is addressed to the agent, asks a "
            "question nobody else is named to answer, continues a topic the "
            "agent was part of, or clearly needs the agent's input. "
            "When unsure and the latest message is a question, join. "
            "Do not join statements that are clearly casual chat between "
            "humans with no question for the agent."
        )
        judge_prompt = (
            "You are deciding whether an AI agent named "
            f"{self.profile_name} should join a group chat conversation. "
            f"{criteria} "
            "Reply with exactly YES or NO.\n\n"
            "Recent conversation:\n" + "\n".join(history or ["(none)"]) +
            f"\n\nLatest message:\n{author}: "
            f"{content[: self.config.contextual_message_chars]}"
        )
        try:
            verdict = self._relay_call_queued(self.default_model, judge_prompt)
        except Exception as exc:
            log_line(
                f"[{self.profile_name}] contextual judge error "
                f"{type(exc).__name__}: {exc}",
                stream=sys.stderr,
            )
            reply_text = offline_reply(exc, self.profile_name, self.default_model)
            self._record_backend_failure("offline" in reply_text)
            return False
        self._record_backend_success()
        log_line(
            f"[{self.profile_name}] contextual verdict={verdict.strip()[:80]!r}"
        )
        return "YES" in verdict.strip().upper()[:20]

    def _role_ids_for(self, message: dict) -> set[str]:
        """역할 멘션이 있을 때만 내 역할 목록을 가져와 서버별로 캐시한다."""
        guild_id = str(message.get("guild_id") or "")
        if not guild_id or not message.get("mention_roles") or not self.my_id:
            return set()
        if guild_id not in self._my_roles:
            try:
                self._my_roles[guild_id] = set(self.rest.get_my_roles(guild_id, self.my_id))
            except Exception as exc:  # 역할 조회 실패 시 사용자 멘션만으로 판정한다
                log_line(
                    f"[{self.profile_name}] role lookup failed guild={guild_id} "
                    f"{type(exc).__name__}: {exc}",
                    stream=sys.stderr,
                )
                return set()
        return self._my_roles[guild_id]

    # -- 메시지 처리 -------------------------------------------------------

    def handle_message(self, message: dict) -> bool:
        """MESSAGE_CREATE 하나를 처리한다. 답장을 보냈으면 True."""
        message_id = str(message.get("id") or "")
        channel_id = str(message.get("channel_id") or "")
        author = message.get("author") or {}
        author_id = str(author.get("id") or "")
        if message_id and message_id in self._seen_message_ids:
            return False
        if message_id:
            self._seen_message_ids[message_id] = None
            while len(self._seen_message_ids) > 1000:
                self._seen_message_ids.pop(next(iter(self._seen_message_ids)))

        timestamp = str(message.get("timestamp") or "")
        if timestamp:
            try:

                sent_at = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                age = (datetime.now(timezone.utc) - sent_at).total_seconds()
                if age > 600 and not message.get("_catchup"):
                    log_line(
                        f"[{self.profile_name}] skip stale msg={message_id} age={int(age)}s"
                    )
                    return False
            except ValueError:  # timestamp를 못 읽으면 신선도 검사만 건너뛴다
                pass
        self._note_message(message)
        my_role_ids = self._role_ids_for(message)
        handle, reason = should_handle(
            message,
            my_id=self.my_id,
            config=self.config,
            my_role_ids=my_role_ids,
            contextual_participation=self.contextual_participation,
            respond_to_everyone=self.respond_to_everyone,
        )
        if not handle:
            if reason.startswith("reject_"):
                log_line(
                    f"[{self.profile_name}] {reason} author={author_id} "
                    f"guild={message.get('guild_id') or '-'} channel={channel_id}"
                )
            return False
        if not channel_id:
            return False
        is_bot_author = bool(author.get("bot")) or bool(message.get("webhook_id"))
        if is_bot_author:
            chain = self._bot_chain.get(channel_id, 0)
            if chain >= self.config.bot_chain_limit:
                log_line(
                    f"[{self.profile_name}] bot chain limit reached channel={channel_id} "
                    f"limit={self.config.bot_chain_limit}"
                )
                if channel_id not in self._bot_chain_notified:
                    self._bot_chain_notified.add(channel_id)
                    try:
                        self.rest.send_message(
                            channel_id,
                            f"[{self.profile_name}] 봇 간 연속 응답이 "
                            f"{self.config.bot_chain_limit}회에 도달해 자동 응답을 "
                            "차단했습니다. 사람이 메시지를 보내기 전까지 "
                            "무응답으로 대기합니다.",
                            reply_to=message_id or None,
                            reply_ping=False,
                        )
                    except Exception as exc:
                        # 안내 발송에 실패하면 다음 봇 메시지에서 다시 시도한다.
                        self._bot_chain_notified.discard(channel_id)
                        log_line(
                            f"[{self.profile_name}] bot chain notice send error "
                            f"msg={message_id}: {type(exc).__name__}: {exc}",
                            stream=sys.stderr,
                        )
                return False
            self._bot_chain[channel_id] = chain + 1

        disabled_until = self.disabled_until
        if disabled_until and datetime.now(timezone.utc) < disabled_until:
            self._refresh_presence()
            if reason == "contextual":
                return False
            until = disabled_until.astimezone().strftime("%Y-%m-%d %H:%M %Z")
            log_line(
                f"[{self.profile_name}] disabled until {until}, "
                f"offline reply msg={message_id}"
            )
            if not self._should_send_offline(channel_id):
                return True
            try:
                self.rest.send_message(
                    channel_id,
                    self._offline_text(self.default_model, f"disabled_until={until}"),
                    reply_to=message_id or None,
                    reply_ping=not is_bot_author,
                )
                self._mark_offline_reply(channel_id)
            except Exception as exc:
                self._seen_message_ids.pop(message_id, None)
                log_line(
                    f"[{self.profile_name}] send error msg={message_id} "
                    f"{type(exc).__name__}: {exc}",
                    stream=sys.stderr,
                )
                return False
            return True
        if reason == "contextual" and (
            self._backend_available is False or self._backend_hold_active()
        ):
            return False
        if reason == "contextual":
            self._busy_start()
            try:
                join = self._should_join_contextually(message)
            finally:
                self._busy_end()
            if not join:
                log_line(
                    f"[{self.profile_name}] contextual skip msg={message_id}"
                )
                return False
        context_lines = self._prompt_context_lines(message)
        prompt_text = build_prompt(
            message, my_id=self.my_id, my_role_ids=my_role_ids,
            attachment_root=self.config.attachment_root,
            context_lines=context_lines,
            everyone_announcement=reason == "everyone_mention",
            context_chars=self.config.prompt_context_chars,
        )
        model, prompt = parse_prompt(
            prompt_text,
            default_model=self.default_model,
            allow_slash_model=self.allow_slash_model,
        )
        if not prompt:
            log_line(
                f"[{self.profile_name}] empty content msg={message_id} reason={reason}; "
                "reply with mention ping, or enable respond_to_all_channel_messages "
                "with MESSAGE_CONTENT in the Developer Portal"
            )
            return False

        log_line(
            f"[{self.profile_name}] handling msg={message_id} author={author_id} "
            f"reason={reason} model={model}"
        )
        # 오프라인 유예 중이면 먼저 알리고 복구 확인 호출은 뒤에서 계속한다.
        immediate_offline_sent = False
        if (
            self.delivery != "poll"
            and model == self.default_model
            and self._backend_hold_active()
            and self._should_send_offline(channel_id)
        ):
            try:
                self.rest.send_message(
                    channel_id,
                    self._offline_text(model),
                    reply_to=message_id or None,
                    reply_ping=not is_bot_author,
                )
                immediate_offline_sent = True
                self._mark_offline_reply(channel_id)
            except Exception as exc:
                log_line(
                    f"[{self.profile_name}] immediate offline send error "
                    f"msg={message_id} {type(exc).__name__}: {exc}",
                    stream=sys.stderr,
                )
        typing_stop = threading.Event()
        typing_thread = threading.Thread(
            target=self._typing_loop, args=(channel_id, typing_stop), daemon=True
        )
        typing_thread.start()
        self._busy_start()
        try:
            reply_text = self._relay_call_queued(model, prompt)
            if model == self.default_model:
                self._record_backend_success()
        except Exception as exc:  # Relay 실패는 채널에 짧게 알리고 로그에 남긴다
            log_line(
                f"[{self.profile_name}] relay error msg={message_id} "
                f"{type(exc).__name__}: {exc}",
                stream=sys.stderr,
            )
            reply_text = offline_reply(exc, self.profile_name, model, message_id)
            if "offline" in reply_text:
                exc_reason = offline_reason_of(exc)
                effective_reason = self.offline_reason or exc_reason
                if effective_reason in ("quota", "rate_limited"):
                    reset_at, _ = estimate_quota_reset(str(exc), self.quota_reset)
                    self._apply_quota_backoff(reset_at)
                reply_text = self._offline_text(model, reason=exc_reason, exc_text=str(exc))
                if self.delivery != "poll" and (
                    immediate_offline_sent or not self._should_send_offline(channel_id)
                ):
                    if model == self.default_model:
                        self._record_backend_failure(True)
                    self._busy_end()
                    return True
            if self.delivery == "poll" and "offline" in reply_text:
                log_line(
                    f"[{self.profile_name}] poll delivery deferred offline reply "
                    f"msg={message_id} grace={self.poll_grace_seconds}s"
                )
                # 작업 중(노랑) 표시는 유예 확인이 끝날 때 그쪽에서 내린다.
                try:
                    self._schedule_poll_offline_check(channel_id, message_id, reply_text)
                except Exception:
                    self._busy_end()
                    raise
                return True
            if model == self.default_model:
                self._record_backend_failure("offline" in reply_text)
        finally:
            typing_stop.set()

        try:
            cleaned, approve_question = extract_approve(reply_text)
            components = None
            if approve_question:
                approval_id = uuid.uuid4().hex[:16]
                self._pending_approvals[approval_id] = {
                    "channel_id": channel_id,
                    "model": model,
                    "question": approve_question,
                    "message_id": message_id,
                }
                cleaned = (cleaned + f"\n승인 요청: {approve_question}").strip()
                components = approve_components(approval_id)
            try:
                cleaned, attachment, attach_error = extract_attachment(
                    cleaned, self.config.attachment_root, self.config.max_attachment_bytes
                )
            except (OSError, ValueError) as exc:
                attachment, attach_error = None, f"attachment check failed: {exc}"
            if attach_error:
                log_line(f"[{self.profile_name}] attachment skipped: {attach_error}")
                cleaned = (cleaned + f"\n(attachment skipped: {attach_error})").strip()
            log_line(
                f"[{self.profile_name}] reply msg={message_id} "
                f"chars={len(cleaned)}"
            )
            try:
                self.rest.send_message(
                    channel_id,
                    cleaned,
                    reply_to=message_id or None,
                    attachment_path=attachment,
                    reply_ping=not is_bot_author,
                    components=components,
                )
                if cleaned.startswith(f"[{self.profile_name}] offline"):
                    self._mark_offline_reply(channel_id)
            except Exception as exc:
                # 전송 실패는 본 것으로 치지 않아 resume 재전송 때 다시 시도할 수 있게 한다
                self._seen_message_ids.pop(message_id, None)
                log_line(
                    f"[{self.profile_name}] send error msg={message_id} "
                    f"{type(exc).__name__}: {exc}",
                    stream=sys.stderr,
                )
                return False
            return True
        finally:
            self._busy_end()

    def _typing_loop(self, channel_id: str, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                self.rest.send_typing(channel_id)
            except Exception:
                pass  # 타이핑 표시는 실패해도 답장 자체를 막지 않는다
            stop.wait(8)

    def _worker_loop(self) -> None:
        while not self._stop.is_set():
            try:
                message = self._queue.get(timeout=1)
            except queue.Empty:
                continue
            try:
                self.handle_message(message)
                self._advance_watermark(
                    str(message.get("channel_id") or ""),
                    str(message.get("id") or ""),
                )
            except Exception as exc:
                log_line(
                    f"[{self.profile_name}] worker error {type(exc).__name__}: {exc}",
                    stream=sys.stderr,
                )
