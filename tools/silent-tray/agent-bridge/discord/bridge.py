"""Discord ↔ OpenAgentRelay 브리지.

한 프로세스가 토큰 있는 프로필(봇) 전부를 프로필별 스레드로 처리한다.
외부 의존성 없이 Python 3 표준 라이브러리만으로 Discord Gateway
웹소켓(핸드셰이크·프레임·하트비트·재연결·resume)과 REST 전송을 구현한다.

기본 응답 방식은 멘션·답글·DM만이다. 이 경우 MESSAGE_CONTENT 특권
인텐트 없이도 본문이 온다. 채널 전체 응답을 켤 때만 그 인텐트를
요청하며, Developer Portal에서도 켜야 한다.
공식 문서: https://docs.discord.com/developers/events/gateway
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import mimetypes
import os
from pathlib import Path
import queue
import random
import re
import socket
import ssl
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import uuid

# 공통 모듈(bridge-client/relay_client.py)을 같은 저장소 안에서 불러온다
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bridge-client"))

from relay_client import (  # noqa: E402
    RelayClient,
    log_line as _client_log_line,
    parse_prompt,
    profile_token,
    relay_token_from_config,
    split_text,
)


TOOL_NAME = "discord"
USER_AGENT = "DiscordBot (https://github.com/s1len7/silent_sdk, 0.1.0)"
DEFAULT_API_BASE = "https://discord.com/api/v10"
MESSAGE_LIMIT = 2000
DEFAULT_PROMPT_CONTEXT_CHARS = 6000

# Gateway 인텐트 (공식 문서 Gateway Intents 표)
INTENT_GUILDS = 1 << 0
INTENT_GUILD_MESSAGES = 1 << 9
INTENT_DIRECT_MESSAGES = 1 << 12
INTENT_MESSAGE_CONTENT = 1 << 15  # 특권 인텐트, 포털에서도 켜야 함

# 초대 권한 (공식 문서 Permissions 표, 최소 권한만. Administrator 금지)
PERM_VIEW_CHANNEL = 1 << 10
PERM_SEND_MESSAGES = 1 << 11
PERM_ATTACH_FILES = 1 << 15
PERM_READ_MESSAGE_HISTORY = 1 << 16
PERM_SEND_MESSAGES_IN_THREADS = 1 << 38
INVITE_PERMISSIONS = (
    PERM_VIEW_CHANNEL
    | PERM_SEND_MESSAGES
    | PERM_ATTACH_FILES
    | PERM_READ_MESSAGE_HISTORY
    | PERM_SEND_MESSAGES_IN_THREADS
)

# 다시 연결해도 소용없는 Gateway 종료 코드 (인증 실패, 잘못된/허용 안 된 인텐트 등)
FATAL_CLOSE_CODES = {4004, 4010, 4011, 4012, 4013, 4014}

# 답장 첨부로 내보내지 않는 파일 이름·확장자 (비밀값 유출 방지)
DENIED_ATTACHMENT_NAMES = {".env", "config.json"}
DENIED_ATTACHMENT_SUFFIXES = {".key", ".pem", ".pfx", ".p12", ".bak"}
DENIED_ATTACHMENT_WORDS = ("credential", "secret", "token", "password")
APPROVE_MARKER_RE = re.compile(r"\[\[approve:\s*(.+?)\]\]", re.DOTALL)
ATTACH_MARKER_RE = re.compile(r"^\[\[attach:\s*(.+?)\s*\]\]\s*$", re.MULTILINE)
SNOWFLAKE_RE = re.compile(r"^\d{5,25}$")


_LOG_FILE: Path | None = None


def set_log_file(path: str | Path | None) -> None:
    """예약 작업 실행에서도 로그가 남도록 파일 로그를 켠다. 5MB 넘으면 한 세대만 보관한다."""
    global _LOG_FILE
    if not path:
        _LOG_FILE = None
        return
    _LOG_FILE = Path(path)
    try:
        _LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        if _LOG_FILE.exists() and _LOG_FILE.stat().st_size > 5 * 1024 * 1024:
            _LOG_FILE.replace(_LOG_FILE.with_suffix(_LOG_FILE.suffix + ".1"))
    except OSError:
        _LOG_FILE = None


def log_line(msg: str, *, stream=None) -> None:
    """공통 콘솔 출력 형식으로 한 줄 출력하고, 켜져 있으면 파일에도 남긴다."""
    _client_log_line(TOOL_NAME, msg, stream=stream)
    if _LOG_FILE is not None:

        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        try:
            with _LOG_FILE.open("a", encoding="utf-8") as handle:
                handle.write(f"{ts} [silent_sdk][{TOOL_NAME}] {msg}\n")
        except OSError:
            pass


def gateway_intents(respond_to_all: bool) -> int:
    """응답 방식에 맞는 인텐트 값을 만든다."""
    intents = INTENT_GUILDS | INTENT_GUILD_MESSAGES | INTENT_DIRECT_MESSAGES
    if respond_to_all:
        intents |= INTENT_MESSAGE_CONTENT
    return intents


def invite_url(application_id: str) -> str:
    """최소 권한 봇 초대 URL을 만든다."""
    app_id = str(application_id).strip()
    if not SNOWFLAKE_RE.match(app_id):
        raise ValueError(f"Invalid application_id: {application_id!r}")
    query = urllib.parse.urlencode(
        {"client_id": app_id, "scope": "bot", "permissions": INVITE_PERMISSIONS}
    )
    return f"https://discord.com/oauth2/authorize?{query}"


def _id_set(values) -> set[str]:
    return {str(value).strip() for value in (values or []) if str(value).strip()}


# ---------------------------------------------------------------------------
# 메시지 판정 (순수 함수, 테스트 대상)
# ---------------------------------------------------------------------------


def is_mentioned(message: dict, my_id: str, my_role_ids=()) -> bool:
    """메시지가 나를 명시 멘션했는지 본다.

    봇 초대 때 생기는 통합 역할(앱 이름과 같은 역할) 멘션도 나를 부른
    것으로 본다. 역할 멘션은 mentions가 아니라 mention_roles에 온다.
    """
    if not my_id:
        return False
    for mention in message.get("mentions") or []:
        if str(mention.get("id") or "") == my_id:
            return True
    role_ids = {str(role_id) for role_id in (my_role_ids or ())}
    return bool(role_ids & {str(r) for r in (message.get("mention_roles") or [])})


def is_reply_to_me(message: dict, my_id: str) -> bool:
    """메시지가 내 메시지에 대한 답글인지 본다."""
    referenced = message.get("referenced_message") or {}
    author = referenced.get("author") or {}
    return bool(my_id) and str(author.get("id") or "") == my_id


def should_handle(message: dict, *, my_id: str, config: "DiscordConfig", my_role_ids=(), contextual_participation: bool | None = None, respond_to_everyone: bool = False) -> tuple[bool, str]:
    """메시지를 처리할지 (여부, 사유)로 반환한다.

    사유는 로그에 남길 짧은 영어 코드다. 거부(reject_*)는 허용 목록에
    없어서 막은 경우로, 발신자 ID를 로그에 남겨 설정을 쉽게 한다.
    """
    author = message.get("author") or {}
    author_id = str(author.get("id") or "")
    if not author_id:
        return False, "skip_no_author"
    if my_id and author_id == my_id:
        return False, "skip_self"
    if message.get("type", 0) not in (0, 19):  # 기본 메시지, 답글만
        return False, "skip_message_type"

    guild_id = str(message.get("guild_id") or "")
    is_dm = not guild_id
    is_bot = bool(author.get("bot")) or bool(message.get("webhook_id"))

    if is_bot:
        # 봇끼리는 명시 멘션 + 허용 목록에 있을 때만 응답해 에코 루프를 막는다
        if not is_mentioned(message, my_id, my_role_ids):
            return False, "skip_bot_no_mention"
        if author_id not in config.allowed_bot_ids:
            return False, "reject_bot_not_allowed"
    else:
        if author_id not in config.allowed_user_ids:
            return False, "reject_user_not_allowed"

    if not is_dm and guild_id not in config.allowed_guild_ids:
        return False, "reject_guild_not_allowed"
    channel_id = str(message.get("channel_id") or "")
    if not is_dm and config.allowed_channel_ids and channel_id not in config.allowed_channel_ids:
        return False, "reject_channel_not_allowed"

    if is_dm:
        return True, "dm"
    if is_mentioned(message, my_id, my_role_ids):
        return True, "mention"
    if is_reply_to_me(message, my_id):
        return True, "reply"
    if message.get("mention_everyone") and not is_bot:
        # 지시자(허용 목록의 사람)의 @everyone은 관리자급 프로필
        # (respond_to_everyone)만 확인 답장하고 나머지는 읽되 답하지 않는다.
        # 봇의 @everyone은 위 봇 분기에서 명시 멘션이 없으면 이미 버려진다.
        if respond_to_everyone:
            return True, "everyone_mention"
        return False, "skip_everyone_not_manager"
    if config.respond_to_all_channel_messages and not is_bot:
        return True, "channel_all"
    # 프로필 설정이 있으면 전역 설정을 덮는다. poll 프로필처럼 외부에서
    # 직접 읽고 답하는 봇은 멘션 없는 글을 넘기지 않게 끌 수 있다.
    contextual = config.contextual_participation if contextual_participation is None else contextual_participation
    if contextual and not is_bot:
        # 다른 사람·봇을 멘션한 글은 그쪽에게 한 말이므로 끼어들지 않는다.
        others = [
            str(m.get("id") or "")
            for m in (message.get("mentions") or [])
            if str(m.get("id") or "") not in ("", my_id, author_id)
        ]
        other_roles = [
            str(r) for r in (message.get("mention_roles") or [])
            if str(r) not in {str(x) for x in (my_role_ids or ())}
        ]
        if others or other_roles:
            return False, "skip_addressed_to_other"
        # 멘션 없는 글은 맥락 판단 후보로 넘긴다. 실제 참여 여부는
        # handle_message에서 최근 대화 맥락을 보고 결정한다.
        return True, "contextual"
    return False, "skip_not_addressed"


def strip_my_mentions(content: str, my_id: str, my_role_ids=()) -> str:
    """본문에서 나를 향한 멘션 표기를 지운다."""
    if not my_id:
        return (content or "").strip()
    text = (content or "").replace(f"<@!{my_id}>", " ").replace(f"<@{my_id}>", " ")
    for role_id in my_role_ids or ():
        text = text.replace(f"<@&{role_id}>", " ")
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def attachment_lines(message: dict) -> list[str]:
    """첨부 파일 정보를 프롬프트에 붙일 줄로 만든다."""
    lines = []
    for attachment in message.get("attachments") or []:
        name = re.sub(r"[\r\n\[\]`]", " ", str(attachment.get("filename") or "file"))[:100]
        url = str(attachment.get("url") or "")
        size = attachment.get("size")
        content_type = str(attachment.get("content_type") or "")
        detail = ", ".join(
            part for part in [content_type, f"{size} bytes" if size else ""] if part
        )
        lines.append(f"[attachment: {name} ({detail}) {url}]".replace(" ()", ""))
    return lines



def format_context(before_msgs, anchor_msg, after_msgs, *, chars: int, my_id: str = "") -> list[str]:
    """기준 글 앞/뒤 글을 프롬프트 문맥 블록 줄로 만든다. 기준 글은 >>> 표시."""
    def line(msg, marker=""):
        author = msg.get("author") or {}
        name = re.sub(r"[\r\n\[\]]", " ", str(author.get("username") or "?"))[:50]
        if my_id and str(author.get("id") or "") == my_id:
            name += " (you)"
        text = re.sub(r"\s+", " ", str(msg.get("content") or "")).strip()
        if len(text) > chars:
            # 잘린 사실을 표시하지 않으면 에이전트가 원 지시가 중간에
            # 끊긴 것으로 보고 조사를 거부한다.
            text = text[:chars] + " …[truncated]"
        return f"{marker}{name}: {text}" if text else f"{marker}{name}: (no text)"

    rows = [line(m) for m in before_msgs]
    if anchor_msg:
        rows.append(line(anchor_msg, marker=">>> "))
    rows += [line(m) for m in after_msgs]
    if not rows:
        return []
    return ["[context around the mentioned message, oldest first]"] + rows + ["[/context]"]


def build_prompt(message: dict, *, my_id: str, my_role_ids=(), attachment_root: str = "", context_lines=(), everyone_announcement: bool = False, context_chars: int = DEFAULT_PROMPT_CONTEXT_CHARS) -> str:
    """발신자·답글 맥락·본문·첨부 정보를 합쳐 에이전트 프롬프트를 만든다."""
    text = strip_my_mentions(str(message.get("content") or ""), my_id, my_role_ids)
    author = message.get("author") or {}
    username = re.sub(r"[\r\n\[\]]", " ", str(author.get("username") or ""))[:50]
    header = []
    if username:
        header.append(f"[sender: {username}]")
    referenced = message.get("referenced_message") or {}
    if referenced:
        ref_author = referenced.get("author") or {}
        ref_name = re.sub(r"[\r\n\[\]]", " ", str(ref_author.get("username") or ""))[:50]
        ref_text = strip_my_mentions(str(referenced.get("content") or ""), my_id, my_role_ids)
        if len(ref_text) > context_chars:
            ref_text = ref_text[:context_chars] + " …[truncated]"
        if ref_text:
            header.append(f"[replying to {ref_name}: {ref_text}]")
    if everyone_announcement:
        header.append(
            "[This is an @everyone announcement from the director. You are a "
            "manager-level responder; other agents will not reply. Confirm "
            "briefly, and answer or act only if the message asks for it.]"
        )
    header.append(
        "[You are replying in a Discord channel through a bridge. Your reply "
        "text is posted to the channel as your message; you have no Discord "
        "tool and do not need one. This is a single turn: do the work now "
        "with the tools you have and put the complete result in this reply. "
        "Do not stop after only announcing or declaring what you will do; "
        "if asked to declare first, declare at the top of this same reply "
        "and then continue.]"
    )
    header.append(
        "[If you need the user's approval before continuing, end your reply "
        "with [[approve: question]] and Discord will show approve/cancel buttons.]"
    )
    header.append(
        "[Do not create test or scratch files in the repository root. "
        "Put temporary files under tmp/ and clean them up when done.]"
    )
    if attachment_root:
        header.append(
            "[To send a file in Discord, save it under "
            f"{attachment_root} and include [[attach: filename]] in your reply.]"
        )
    lines = attachment_lines(message)
    parts = header + list(context_lines) + ([text] if text else []) + lines
    return "\n".join(parts).strip()


def extract_approve(reply_text: str) -> tuple[str, str]:
    """답장의 [[approve: 질문]] 표시를 승인 질문으로 바꾼다."""
    match = APPROVE_MARKER_RE.search(reply_text or "")
    if not match:
        return reply_text, ""
    cleaned = APPROVE_MARKER_RE.sub("", reply_text).strip()
    return cleaned, match.group(1).strip()[:500]


def approve_components(approval_id: str) -> list[dict]:
    """허락/취소 버튼 컴포넌트를 만든다."""
    return [{
        "type": 1,
        "components": [
            {"type": 2, "style": 3, "label": "허락", "custom_id": f"approve:{approval_id}:yes"},
            {"type": 2, "style": 4, "label": "취소", "custom_id": f"approve:{approval_id}:no"},
        ],
    }]


def ext_approve_components(approval_id: str, disabled: bool = False) -> list[dict]:
    """외부(클라우드 등) 승인 요청용 버튼 컴포넌트를 만든다."""
    return [{
        "type": 1,
        "components": [
            {
                "type": 2, "style": 3, "label": "승인",
                "custom_id": f"ext_approve:{approval_id}:yes", "disabled": disabled,
            },
            {
                "type": 2, "style": 4, "label": "거절",
                "custom_id": f"ext_approve:{approval_id}:no", "disabled": disabled,
            },
        ],
    }]


def extract_attachment(reply_text: str, attachment_root: str, max_bytes: int) -> tuple[str, Path | None, str]:
    """답장의 [[attach: 경로]] 표시를 실제 첨부 파일로 바꾼다.

    attachment_root가 비어 있으면 첨부는 꺼진 상태다. 루트 밖 경로와
    비밀값으로 보이는 파일은 거부하고 그 사유를 세 번째 값으로 돌려준다.
    """
    match = ATTACH_MARKER_RE.search(reply_text or "")
    if not match:
        return reply_text, None, ""
    cleaned = ATTACH_MARKER_RE.sub("", reply_text).strip()
    if not attachment_root:
        return cleaned, None, "attachment_root is not configured"
    root = Path(attachment_root).expanduser().resolve()
    candidate = (root / match.group(1).strip()).resolve()
    if root not in candidate.parents and candidate != root:
        return cleaned, None, "attachment path is outside attachment_root"
    relative_parts = candidate.relative_to(root).parts
    lowered = candidate.name.lower()
    if (
        any(part.startswith(".") for part in relative_parts)
        or lowered in DENIED_ATTACHMENT_NAMES
        or lowered.startswith((".env", "id_"))
        or any(word in lowered for word in DENIED_ATTACHMENT_WORDS)
        or candidate.suffix.lower() in DENIED_ATTACHMENT_SUFFIXES
    ):
        return cleaned, None, "attachment file name is denied"
    if not candidate.is_file():
        return cleaned, None, "attachment file not found"
    if candidate.stat().st_size > max_bytes:
        return cleaned, None, "attachment file is too large"
    return cleaned, candidate, ""


# ---------------------------------------------------------------------------
# 설정
# ---------------------------------------------------------------------------


class DiscordConfig:
    """브리지 공통 설정. 프로필별 차이는 profiles 항목으로만 둔다."""

    def __init__(self, raw: dict):
        self.raw = raw
        self.api_base = str(raw.get("discord_api_base") or DEFAULT_API_BASE).rstrip("/")
        self.gateway_url = str(raw.get("gateway_url") or "").strip()
        self.relay_url = str(raw.get("relay_url") or "http://localhost:14674")
        self.allowed_user_ids = _id_set(raw.get("allowed_user_ids"))
        self.allowed_guild_ids = _id_set(raw.get("allowed_guild_ids"))
        self.allowed_bot_ids = _id_set(raw.get("allowed_bot_ids"))
        self.allowed_channel_ids = _id_set(raw.get("allowed_channel_ids"))
        try:
            self.bot_chain_limit = max(0, int(raw.get("bot_chain_limit", 3)))
        except (TypeError, ValueError):
            self.bot_chain_limit = 3
        self.respond_to_all_channel_messages = bool(
            raw.get("respond_to_all_channel_messages", False)
        )
        # 기본값 False: 멘션·답글·DM에만 반응한다. True면 멘션 없는
        # 채널 글도 맥락상 참여할 말인지 판단해 참여한다.
        self.contextual_participation = bool(
            raw.get("contextual_participation", False)
        )
        # 맥락 판단 파라미터. 전부 config.json에서 바꿀 수 있다.
        # 숫자면 최근 N개, "all"이면 채널 전체 기록을 읽고 판단한다(None).
        recent_raw = raw.get("contextual_recent_messages", 10)
        if isinstance(recent_raw, str) and recent_raw.strip().lower() == "all":
            self.contextual_recent_messages = None
        else:
            try:
                self.contextual_recent_messages = max(1, int(recent_raw or 10))
            except (TypeError, ValueError):
                self.contextual_recent_messages = 10
        try:
            self.contextual_history_chars = max(
                1, int(raw.get("contextual_history_chars") or 300)
            )
        except (TypeError, ValueError):
            self.contextual_history_chars = 300
        try:
            self.contextual_message_chars = max(
                1, int(raw.get("contextual_message_chars") or 500)
            )
        except (TypeError, ValueError):
            self.contextual_message_chars = 500
        # 비어 있으면 코드의 기본 판단 기준을 쓴다.
        # 프롬프트 문맥 주입: 기준 글(답장 대상 또는 멘션 글) 앞/뒤 개수.
        try:
            self.prompt_context_before = min(
                50, max(0, int(raw.get("prompt_context_before", 7)))
            )
        except (TypeError, ValueError):
            self.prompt_context_before = 7
        try:
            self.prompt_context_after = min(
                50, max(0, int(raw.get("prompt_context_after", 3)))
            )
        except (TypeError, ValueError):
            self.prompt_context_after = 3
        try:
            self.prompt_context_chars = max(
                1, int(raw.get("prompt_context_chars") or DEFAULT_PROMPT_CONTEXT_CHARS)
            )
        except (TypeError, ValueError):
            self.prompt_context_chars = DEFAULT_PROMPT_CONTEXT_CHARS
        self.contextual_judge_criteria = str(
            raw.get("contextual_judge_criteria") or ""
        ).strip()
        try:
            self.catchup_hours = max(0.0, float(raw.get("catchup_hours", 24)))
        except (TypeError, ValueError):
            self.catchup_hours = 24.0
        self.attachment_root = str(raw.get("attachment_root") or "").strip()
        try:
            self.max_attachment_bytes = int(raw.get("max_attachment_bytes") or 10 * 1024 * 1024)
        except (TypeError, ValueError):
            self.max_attachment_bytes = 10 * 1024 * 1024
        # 릴레이가 다른 에이전트 요청으로 바쁘면(429) 오류로 끝내지 않고
        # 큐처럼 기다렸다가 다시 시도한다.
        try:
            self.relay_queue_max_wait_seconds = max(
                0, int(raw.get("relay_queue_max_wait_seconds") or 600)
            )
        except (TypeError, ValueError):
            self.relay_queue_max_wait_seconds = 600
        try:
            self.relay_timeout_seconds = max(
                30, int(raw.get("relay_timeout_seconds") or 600)
            )
        except (TypeError, ValueError):
            self.relay_timeout_seconds = 600
        try:
            self.relay_queue_poll_seconds = max(
                1, int(raw.get("relay_queue_poll_seconds") or 5)
            )
        except (TypeError, ValueError):
            self.relay_queue_poll_seconds = 5
        self.offline_wait_profiles = raw.get("offline_wait_profiles") or []
        # 접속 상태(초록·노랑·빨강)를 백엔드 기준으로 다시 판정하는 간격.
        try:
            self.presence_check_seconds = min(
                86400, max(5, int(raw.get("presence_check_seconds") or 60))
            )
        except (TypeError, ValueError, OverflowError):
            self.presence_check_seconds = 60
        self.state_dir = str(raw.get("state_dir") or "").strip()
        self.profiles: dict = raw.get("profiles") or {}

    def intents_for(self, profile_cfg: dict) -> int:
        """프로필 하나의 Gateway 인텐트. 본문 인텐트는 필요한 프로필만 요청한다."""
        contextual = profile_cfg.get("contextual_participation")
        if not isinstance(contextual, bool):
            contextual = self.contextual_participation
        return gateway_intents(
            self.respond_to_all_channel_messages
            or contextual
            or profile_cfg.get("respond_to_everyone") is True
        )

    @property
    def intents(self) -> int:
        """전 프로필 합집합. 설정 점검 표시용이며 실제 identify에는 쓰지 않는다."""
        # 프로필 override로 맥락 참여를 켠 봇도 본문 인텐트가 필요하다.
        profile_contextual = any(
            isinstance(prof, dict) and prof.get("contextual_participation") is True
            for prof in self.profiles.values()
        )
        # @everyone 공지 본문을 읽으려면 관리자급 프로필도 본문 인텐트가 필요하다.
        profile_everyone = any(
            isinstance(prof, dict) and prof.get("respond_to_everyone") is True
            for prof in self.profiles.values()
        )
        return gateway_intents(
            self.respond_to_all_channel_messages
            or self.contextual_participation
            or profile_contextual
            or profile_everyone
        )


def parse_disabled_until(value) -> datetime | None:
    """프로필 disabled_until(ISO 8601, 시간대 포함)을 읽는다. 비면 None."""
    text = str(value or "").strip()
    if not text:
        return None
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("disabled_until must include a timezone")
    return parsed


def model_available(models: dict, model: str) -> bool:
    """릴레이 /health의 models 표에서 모델이 답할 수 있는지 판정한다.

    fallback 모델은 주 어댑터가 있을 때 호출이 실패한 경우에만 쓰이므로
    주 모델이 등록돼 있지 않으면 fallback이 살아 있어도 답할 수 없다.
    """
    route = models.get(model) if isinstance(models, dict) else None
    return bool(
        isinstance(route, dict) and route.get("enabled") and route.get("registered")
    )


def validate_config(raw: dict) -> tuple[list[str], list[str]]:
    """설정 오류와 경고를 (errors, warnings)로 반환한다."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(raw, dict):
        return ["config root must be a JSON object"], warnings
    profiles = raw.get("profiles")
    if not isinstance(profiles, dict) or not profiles:
        errors.append("profiles must be a non-empty object")
        profiles = {}
    for name, prof in profiles.items():
        if not isinstance(prof, dict):
            errors.append(f"profile {name}: must be an object")
            continue
        if not prof.get("default_model"):
            errors.append(f"profile {name}: default_model is required")
        token_env = str(prof.get("token_env") or f"DISCORD_{name.upper()}_TOKEN")
        if not re.match(r"^[A-Z][A-Z0-9_]*$", token_env):
            errors.append(f"profile {name}: token_env looks invalid: {token_env}")
        app_id = str(prof.get("application_id") or "").strip()
        if app_id and not SNOWFLAKE_RE.match(app_id):
            errors.append(f"profile {name}: application_id must be a numeric ID")
        delivery = str(prof.get("delivery") or "realtime").strip().lower()
        if delivery not in ("realtime", "poll"):
            errors.append(f"profile {name}: delivery must be 'realtime' or 'poll'")
        if "contextual_participation" in prof and not isinstance(
            prof.get("contextual_participation"), bool
        ):
            errors.append(f"profile {name}: contextual_participation must be true or false")
        if "respond_to_everyone" in prof and not isinstance(
            prof.get("respond_to_everyone"), bool
        ):
            errors.append(f"profile {name}: respond_to_everyone must be true or false")
        if "poll_grace_seconds" in prof:
            grace = prof.get("poll_grace_seconds")
            if isinstance(grace, bool) or not isinstance(grace, (int, float)) or grace < 0:
                errors.append(f"profile {name}: poll_grace_seconds must be a non-negative number")
        if "backend_unavailable_hold_seconds" in prof:
            hold = prof.get("backend_unavailable_hold_seconds")
            if (
                isinstance(hold, bool)
                or not isinstance(hold, (int, float))
                or not math.isfinite(hold)
                or hold < 0
                or hold > 86400
            ):
                errors.append(
                    f"profile {name}: backend_unavailable_hold_seconds "
                    "must be a number between 0 and 86400"
                )
        if "disabled_until" in prof and prof.get("disabled_until") not in ("", None):
            try:
                until = parse_disabled_until(prof.get("disabled_until"))
            except (TypeError, ValueError):
                errors.append(
                    f"profile {name}: disabled_until must be ISO 8601 with timezone"
                )
            else:
                if until and until < datetime.now(timezone.utc):
                    warnings.append(
                        f"profile {name}: disabled_until is in the past: "
                        f"{prof.get('disabled_until')}"
                    )
    if "presence_check_seconds" in raw:
        interval = raw.get("presence_check_seconds")
        if (
            isinstance(interval, bool)
            or not isinstance(interval, (int, float))
            or not math.isfinite(interval)
            or interval < 5
            or interval > 86400
        ):
            errors.append("presence_check_seconds must be a finite number between 5 and 86400")
    for key in ("allowed_user_ids", "allowed_guild_ids", "allowed_bot_ids", "allowed_channel_ids"):
        values = raw.get(key) or []
        if not isinstance(values, list):
            errors.append(f"{key} must be a list")
            continue
        for value in values:
            if not SNOWFLAKE_RE.match(str(value).strip()):
                errors.append(f"{key}: not a numeric ID: {value!r}")
    if not (raw.get("allowed_user_ids") or []):
        warnings.append(
            "allowed_user_ids is empty: no human message will be answered "
            "(rejected sender IDs are logged)"
        )
    if not (raw.get("allowed_guild_ids") or []):
        warnings.append(
            "allowed_guild_ids is empty: guild messages will be rejected, DM still works"
        )
    if (
        raw.get("respond_to_all_channel_messages")
        or raw.get("contextual_participation")
        or any(
            isinstance(prof, dict)
            and (
                prof.get("contextual_participation") is True
                or prof.get("respond_to_everyone") is True
            )
            for prof in profiles.values()
        )
    ):
        warnings.append(
            "channel content reading is on for some profiles: enable MESSAGE_CONTENT "
            "in the Developer Portal for those bots, or their gateway closes with 4014"
        )
    if not str(raw.get("relay_url") or "").strip():
        warnings.append("relay_url is empty: default http://localhost:14674 will be used")

    def _is_local(url: str) -> bool:
        host = urllib.parse.urlparse(url).hostname or ""
        return host in ("localhost", "127.0.0.1", "::1")

    api_base = str(raw.get("discord_api_base") or DEFAULT_API_BASE)
    if not (api_base.startswith("https://") or (api_base.startswith("http://") and _is_local(api_base))):
        errors.append("discord_api_base must be https:// (http only for localhost tests)")
    gateway_url = str(raw.get("gateway_url") or "").strip()
    if gateway_url and not (
        gateway_url.startswith("wss://") or (gateway_url.startswith("ws://") and _is_local(gateway_url))
    ):
        errors.append("gateway_url must be wss:// (ws only for localhost tests)")
    relay_url = str(raw.get("relay_url") or "").strip()
    if relay_url and not (
        relay_url.startswith("https://") or (relay_url.startswith("http://") and _is_local(relay_url))
    ):
        errors.append("relay_url must be https:// unless it is localhost")
    token_envs = [
        str(prof.get("token_env") or f"DISCORD_{name.upper()}_TOKEN")
        for name, prof in profiles.items()
        if isinstance(prof, dict)
    ]
    duplicates = sorted({env for env in token_envs if token_envs.count(env) > 1})
    if duplicates:
        errors.append(f"duplicate token_env across profiles: {', '.join(duplicates)}")
    attachment_root = str(raw.get("attachment_root") or "").strip()
    if attachment_root and not Path(attachment_root).expanduser().is_dir():
        warnings.append(f"attachment_root does not exist: {attachment_root}")
    return errors, warnings


def load_config(config_path: str | Path) -> DiscordConfig:
    raw = json.loads(Path(config_path).read_text(encoding="utf-8-sig"))
    errors, _warnings = validate_config(raw)
    if errors:
        raise ValueError("Invalid config: " + "; ".join(errors))
    return DiscordConfig(raw)


# ---------------------------------------------------------------------------
# REST 클라이언트
# ---------------------------------------------------------------------------


class DiscordAPIError(Exception):
    """Discord REST 오류. 토큰은 담지 않는다."""

    def __init__(self, status: int, detail: str):
        super().__init__(f"Discord API HTTP {status}: {detail}")
        self.status = status
        self.detail = detail


class DiscordRestClient:
    """봇 토큰 하나로 Discord REST를 호출한다. 429는 retry_after만큼 쉰다."""

    def __init__(
        self,
        token: str,
        *,
        api_base: str = DEFAULT_API_BASE,
        timeout_sec: int = 30,
        max_retries: int = 3,
        sleep=time.sleep,
    ):
        self.token = token
        self.api_base = api_base.rstrip("/")
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self._sleep = sleep

    def _request_once(self, method: str, path: str, *, body=None, raw_body=None, content_type=None):
        data = raw_body
        headers = {
            "Authorization": f"Bot {self.token}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif content_type:
            headers["Content-Type"] = content_type
        req = urllib.request.Request(
            f"{self.api_base}{path}", data=data, headers=headers, method=method
        )
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}

    def request(
        self, method: str, path: str, *, body=None, raw_body=None, content_type=None,
        max_retries: int | None = None,
    ):
        """429·5xx·네트워크 오류는 제한 횟수만큼 재시도하고, 그 밖의 오류는 올린다."""
        retries = self.max_retries if max_retries is None else max_retries
        attempt = 0
        while True:
            attempt += 1
            try:
                return self._request_once(
                    method, path, body=body, raw_body=raw_body, content_type=content_type
                )
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    detail = exc.read().decode("utf-8", "replace").strip()
                except OSError:
                    pass
                if exc.code == 429 and attempt <= retries:
                    wait = self._retry_after(detail, exc.headers)
                    log_line(f"rate limited on {method} {path}, waiting {wait:.2f}s")
                    self._sleep(wait)
                    continue
                if exc.code >= 500 and attempt <= retries:
                    self._sleep(min(2**attempt, 10))
                    continue
                raise DiscordAPIError(exc.code, detail[:300] or str(exc.reason)) from exc
            except (urllib.error.URLError, OSError):
                if attempt <= retries:
                    self._sleep(min(2**attempt, 10))
                    continue
                raise

    @staticmethod
    def _retry_after(detail: str, headers) -> float:
        try:
            value = float(json.loads(detail).get("retry_after"))
            if value >= 0:
                return min(value, 60.0)
        except (ValueError, TypeError, AttributeError):
            pass
        try:
            return min(60.0, max(0.0, float(headers.get("Retry-After"))))
        except (TypeError, ValueError, AttributeError):
            return 1.0

    def get_my_roles(self, guild_id: str, my_id: str) -> list[str]:
        """이 서버에서 내 봇 계정이 가진 역할 ID 목록을 가져온다."""
        _, data = self.request("GET", f"/guilds/{guild_id}/members/{my_id}")
        return [str(role_id) for role_id in (data.get("roles") or [])]

    def get_guild_channels(self, guild_id: str) -> list[dict]:
        _, data = self.request("GET", f"/guilds/{guild_id}/channels")
        return data if isinstance(data, list) else []

    def get_channel_messages(
        self, channel_id: str, limit: int = 50,
        after: str | None = None, before: str | None = None,
    ) -> list[dict]:
        query = f"limit={limit}"
        if after:
            query += f"&after={after}"
        elif before:
            query += f"&before={before}"
        _, data = self.request("GET", f"/channels/{channel_id}/messages?{query}")
        return data if isinstance(data, list) else []

    def get_gateway_bot(self) -> dict:
        _, data = self.request("GET", "/gateway/bot")
        return data

    def send_typing(self, channel_id: str) -> None:
        # 타이핑 표시는 재시도 없이 한 번만 보내고 실패하면 버린다
        self.request("POST", f"/channels/{channel_id}/typing", body={}, max_retries=0)

    def interaction_callback(self, interaction_id: str, token: str, content: str) -> None:
        """버튼 클릭에 임시 메시지로 답한다."""
        self.request(
            "POST",
            f"/interactions/{interaction_id}/{token}/callback",
            body={"type": 4, "data": {"content": content, "flags": 64}},
        )

    def interaction_update_components(
        self, interaction_id: str, token: str, components: list[dict]
    ) -> None:
        """원본 메시지의 버튼 컴포넌트를 갱신(비활성화 등)한다."""
        self.request(
            "POST",
            f"/interactions/{interaction_id}/{token}/callback",
            body={"type": 7, "data": {"components": components}},
        )

    def send_message(
        self,
        channel_id: str,
        content: str,
        *,
        reply_to: str | None = None,
        attachment_path: Path | None = None,
        reply_ping: bool = True,
        components: list[dict] | None = None,
    ) -> list[dict]:
        """2,000자 단위로 나눠 보내고 보낸 메시지 목록을 반환한다.

        첫 조각만 답글 참조를 달고, 첨부는 마지막 조각에 붙인다.
        @everyone·역할 멘션은 막고 사용자·봇 멘션만 허용한다.
        """
        chunks = split_text(content, MESSAGE_LIMIT)
        if not chunks and attachment_path is None:
            chunks = ["(empty reply)"]
        if not chunks:
            chunks = [""]
        sent: list[dict] = []
        for index, chunk in enumerate(chunks):
            payload: dict = {
                "content": chunk,
                "allowed_mentions": {"parse": ["users"], "replied_user": reply_ping},
                # 재시도해도 같은 조각이 두 번 게시되지 않게 멱등 키를 단다
                "nonce": uuid.uuid4().hex[:25],
                "enforce_nonce": True,
            }
            if index == 0 and reply_to:
                payload["message_reference"] = {
                    "message_id": reply_to,
                    "fail_if_not_exists": False,
                }
            if components and index == len(chunks) - 1:
                payload["components"] = components
            attach = attachment_path if index == len(chunks) - 1 else None
            try:
                if attach is not None:
                    _, data = self._send_with_attachment(channel_id, payload, attach)
                else:
                    _, data = self.request(
                        "POST", f"/channels/{channel_id}/messages", body=payload
                    )
            except Exception:
                log_line(
                    f"send failed at chunk {index + 1}/{len(chunks)} channel={channel_id}",
                    stream=sys.stderr,
                )
                raise
            sent.append(data)
        return sent

    def _send_with_attachment(self, channel_id: str, payload: dict, path: Path):
        boundary = f"silent-sdk-{uuid.uuid4().hex}"
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        file_bytes = path.read_bytes()
        parts = [
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="payload_json"\r\n',
            b"Content-Type: application/json\r\n\r\n",
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            b"\r\n",
            f"--{boundary}\r\n".encode(),
            (
                'Content-Disposition: form-data; name="files[0]"; '
                f'filename="{path.name.replace(chr(34), chr(39))}"\r\n'
            ).encode("utf-8"),
            f"Content-Type: {mime}\r\n\r\n".encode(),
            file_bytes,
            b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ]
        return self.request(
            "POST",
            f"/channels/{channel_id}/messages",
            raw_body=b"".join(parts),
            content_type=f"multipart/form-data; boundary={boundary}",
        )


# ---------------------------------------------------------------------------
# 웹소켓 (표준 라이브러리만으로 RFC 6455 클라이언트 최소 구현)
# ---------------------------------------------------------------------------

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
OP_CONTINUATION = 0x0
OP_TEXT = 0x1
OP_BINARY = 0x2
OP_CLOSE = 0x8
OP_PING = 0x9
OP_PONG = 0xA


class GatewayClosed(Exception):
    """Gateway 연결이 닫혔다. code가 종료 코드다."""

    def __init__(self, code: int | None, reason: str = ""):
        super().__init__(f"gateway closed code={code} {reason}".strip())
        self.code = code
        self.reason = reason


def encode_frame(opcode: int, payload: bytes, *, mask_key: bytes | None = None) -> bytes:
    """클라이언트 프레임 하나를 만든다. 클라이언트 프레임은 항상 마스킹한다."""
    if mask_key is None:
        mask_key = os.urandom(4)
    header = bytearray([0x80 | opcode])
    length = len(payload)
    if length < 126:
        header.append(0x80 | length)
    elif length <= 0xFFFF:
        header.append(0x80 | 126)
        header += struct.pack("!H", length)
    else:
        header.append(0x80 | 127)
        header += struct.pack("!Q", length)
    header += mask_key
    masked = bytes(byte ^ mask_key[index % 4] for index, byte in enumerate(payload))
    return bytes(header) + masked


def decode_frame_header(first: int, second: int) -> tuple[bool, int, bool, int]:
    """프레임 앞 2바이트에서 (fin, opcode, masked, length_code)를 뽑는다."""
    return bool(first & 0x80), first & 0x0F, bool(second & 0x80), second & 0x7F


class WebSocketConnection:
    """소켓 하나를 감싼 웹소켓 연결. 텍스트 메시지 단위로 주고받는다."""

    def __init__(self, sock: socket.socket, buffered):
        self._sock = sock
        self._buffered = buffered
        self._send_lock = threading.Lock()
        self._closed = False

    @classmethod
    def connect(cls, url: str, *, timeout_sec: int = 30) -> "WebSocketConnection":
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("ws", "wss"):
            raise ValueError(f"Unsupported gateway URL scheme: {parsed.scheme}")
        host = parsed.hostname or ""
        port = parsed.port or (443 if parsed.scheme == "wss" else 80)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        sock = socket.create_connection((host, port), timeout=timeout_sec)
        try:
            if parsed.scheme == "wss":
                context = ssl.create_default_context()
                sock = context.wrap_socket(sock, server_hostname=host)
            sock.settimeout(timeout_sec)
            buffered = sock.makefile("rb")
            key = base64.b64encode(os.urandom(16)).decode("ascii")
            request = (
                f"GET {path} HTTP/1.1\r\n"
                f"Host: {host}:{port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n"
                f"User-Agent: {USER_AGENT}\r\n"
                "\r\n"
            )
            sock.sendall(request.encode("ascii"))
            status_line = buffered.readline(8192).decode("iso-8859-1").strip()
            headers: dict[str, str] = {}
            while True:
                line = buffered.readline(8192).decode("iso-8859-1")
                if line in ("\r\n", "\n", ""):
                    break
                name, _, value = line.partition(":")
                headers[name.strip().lower()] = value.strip()
            if " 101" not in status_line:
                raise GatewayClosed(None, f"handshake failed: {status_line}")
            expected = base64.b64encode(
                hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()
            ).decode("ascii")
            if headers.get("sec-websocket-accept") != expected:
                raise GatewayClosed(None, "handshake failed: bad Sec-WebSocket-Accept")
            sock.settimeout(None)
            return cls(sock, buffered)
        except BaseException:
            try:
                sock.close()
            except OSError:
                pass
            raise

    def set_timeout(self, timeout_sec: float | None) -> None:
        self._sock.settimeout(timeout_sec)

    def _read_exact(self, count: int) -> bytes:
        chunks = []
        remaining = count
        while remaining > 0:
            chunk = self._buffered.read(remaining)
            if not chunk:
                raise GatewayClosed(None, "connection closed by peer")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def send_frame(self, opcode: int, payload: bytes) -> None:
        frame = encode_frame(opcode, payload)
        with self._send_lock:
            self._sock.sendall(frame)

    def send_json(self, payload: dict) -> None:
        self.send_frame(OP_TEXT, json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def recv_json(self) -> dict:
        """텍스트 메시지 하나를 받아 JSON으로 돌려준다. ping에는 pong으로 답한다."""
        assembled = bytearray()
        while True:
            first, second = self._read_exact(2)
            fin, opcode, masked, length_code = decode_frame_header(first, second)
            if length_code == 126:
                length = struct.unpack("!H", self._read_exact(2))[0]
            elif length_code == 127:
                length = struct.unpack("!Q", self._read_exact(8))[0]
            else:
                length = length_code
            mask_key = self._read_exact(4) if masked else None
            payload = self._read_exact(length) if length else b""
            if mask_key:
                payload = bytes(
                    byte ^ mask_key[index % 4] for index, byte in enumerate(payload)
                )
            if opcode == OP_PING:
                self.send_frame(OP_PONG, payload)
                continue
            if opcode == OP_PONG:
                continue
            if opcode == OP_CLOSE:
                code = struct.unpack("!H", payload[:2])[0] if len(payload) >= 2 else None
                reason = payload[2:].decode("utf-8", "replace") if len(payload) > 2 else ""
                raise GatewayClosed(code, reason)
            if opcode in (OP_TEXT, OP_BINARY, OP_CONTINUATION):
                assembled += payload
                if fin:
                    return json.loads(bytes(assembled).decode("utf-8"))
                continue
            raise GatewayClosed(None, f"unknown websocket opcode {opcode}")

    def close(self, code: int = 4000) -> None:
        """연결을 닫는다. resume하려면 1000·1001이 아닌 코드를 쓴다."""
        if self._closed:
            return
        self._closed = True
        try:
            self.send_frame(OP_CLOSE, struct.pack("!H", code))
        except OSError:
            pass
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self._sock.close()
        except OSError:
            pass
        try:
            self._buffered.close()
        except (OSError, ValueError):
            pass


# ---------------------------------------------------------------------------
# 프로필 브리지
# ---------------------------------------------------------------------------


def offline_reason_of(exc):
    """실패 예외를 짧은 reason 코드로 분류한다. 모르면 None."""
    text = str(exc)
    low = text.lower()
    if "quota" in low or "usage limit" in low or "limit exceeded" in low or "exceeded your" in low or "resource_exhausted" in low or "insufficient" in low and "credit" in low or "free-usage-exhausted" in low:
        return "quota"
    if "rate limit" in low or "too many requests" in low or "HTTP Error 429" in text:
        return "rate_limited"
    if "invalid_auth" in low or "unauthorized" in low or "HTTP Error 401" in text:
        return "auth"
    if isinstance(exc, TimeoutError) or "timed out" in low or "HTTP Error 504" in text:
        return "timeout"
    if "Connection refused" in text:
        return "conn_refused"
    if "HTTP Error 404" in text:
        return "http_404"
    if "HTTP Error 502" in text:
        return "http_502"
    if "HTTP Error 503" in text:
        return "http_503"
    if isinstance(exc, ConnectionError) or "urlopen error" in text:
        return "unreachable"
    return None


def offline_reply(exc, profile_name, model, message_id=None):
    """에이전트 미가동·지연 실패는 offline으로 답하되, 원인을 reason=으로 구분해 남긴다."""
    text = str(exc)
    reason = offline_reason_of(exc)
    if reason:
        return f"[{profile_name}] offline (model={model}, reason={reason})"
    detail = text.strip()[:300]
    suffix = f" (model={model}, msg={message_id})" if message_id else f" (model={model})"
    return f"[{profile_name}] relay error: {type(exc).__name__}" + (f": {detail}" if detail else "") + suffix


KST = timezone(timedelta(hours=9))
_RETRY_AFTER_RE = re.compile(r"retry[-_\s]?after\s*[:=]\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_TRY_AGAIN_RE = re.compile(
    r"try again in\s+(?:(\d+)\s*d)?\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?\s*(?:(\d+)\s*s)?",
    re.IGNORECASE,
)
_RESETS_AT_RE = re.compile(
    r"(?:access\s+)?resets?\s+at\s+([0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2})?(?:Z|[+-][0-9]{2}:?[0-9]{2})?)",
    re.IGNORECASE,
)


def parse_reset_from_error(exc_text: str, now: datetime) -> datetime | None:
    """에러 본문에서 Retry-After / Try again in / Resets at 시각을 파싱한다."""
    if not exc_text:
        return None
    m = _RETRY_AFTER_RE.search(exc_text)
    if m:
        seconds = float(m.group(1))
        if math.isfinite(seconds) and seconds > 0:
            return now.astimezone(timezone.utc) + timedelta(seconds=seconds)
    m = _TRY_AGAIN_RE.search(exc_text)
    if m and any(m.group(i) for i in range(1, 5)):
        days = int(m.group(1) or 0)
        hours = int(m.group(2) or 0)
        minutes = int(m.group(3) or 0)
        secs = int(m.group(4) or 0)
        delta = timedelta(days=days, hours=hours, minutes=minutes, seconds=secs)
        if delta.total_seconds() > 0:
            return now.astimezone(timezone.utc) + delta
    m = _RESETS_AT_RE.search(exc_text)
    if m:
        raw = m.group(1).strip().replace(" ", "T")
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc) if parsed > now.astimezone(timezone.utc) else None
    return None


def next_reset_from_rule(rule: str, now: datetime) -> datetime | None:
    """선언형 quota_reset 규칙으로 다음 회복 시각(UTC)을 계산한다."""
    raw = (rule or "").strip()
    if not raw:
        return None
    now_utc = now.astimezone(timezone.utc)
    if raw == "hourly":
        return now_utc.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    if raw.startswith("monthly@"):
        try:
            day = max(1, min(28, int(raw.split("@", 1)[1].strip())))
        except ValueError:
            return None
        local = now_utc.astimezone(KST)
        candidate = local.replace(day=day, hour=0, minute=0, second=0, microsecond=0)
        if candidate <= local:
            year = local.year + (1 if local.month == 12 else 0)
            month = 1 if local.month == 12 else local.month + 1
            candidate = candidate.replace(year=year, month=month)
        return candidate.astimezone(timezone.utc)
    if raw.startswith("daily@") or raw.startswith("weekly@"):
        # daily@HH:MM <시간대> / weekly@<요일> HH:MM <시간대> (요일은 mon..sun 소문자)
        weekly = raw.startswith("weekly@")
        spec = raw.split("@", 1)[1].strip()
        weekday = None
        if weekly:
            m = re.fullmatch(r"(mon|tue|wed|thu|fri|sat|sun)\s+(.+)", spec)
            if not m:
                return None
            weekday = ("mon", "tue", "wed", "thu", "fri", "sat", "sun").index(m.group(1))
            spec = m.group(2).strip()
        m = re.fullmatch(r"(\d{2}):(\d{2})([+-]\d{2}:\d{2})", spec)
        if m:
            hour, minute, offset_raw = int(m.group(1)), int(m.group(2)), m.group(3)
            sign = 1 if offset_raw[0] == "+" else -1
            oh, om = int(offset_raw[1:3]), int(offset_raw[4:6])
            if oh > 23 or om > 59:
                return None
            tz = timezone(sign * timedelta(hours=oh, minutes=om))
        else:
            m = re.fullmatch(r"(\d{2}):(\d{2})\s+(.+)", spec)
            if not m:
                return None
            hour, minute, tz_name = int(m.group(1)), int(m.group(2)), m.group(3).strip()
            try:
                tz = ZoneInfo(tz_name)
            except (ZoneInfoNotFoundError, ValueError):
                return None
        if not (0 <= hour < 24 and 0 <= minute < 60):
            return None
        local = now_utc.astimezone(tz)
        if weekly:
            # DST 반복 시간대에서 fold가 뒤집히지 않게 날짜로 재구성하고 UTC로 비교한다.
            target = local.date() + timedelta(days=(weekday - local.weekday()) % 7)
            for _ in range(2):
                candidate = datetime(target.year, target.month, target.day, hour, minute, tzinfo=tz)
                # DST 반복 시간대의 두 번째 같은 시각도 후보로 본다.
                for cand in (candidate, candidate.replace(fold=1)):
                    if cand.astimezone(timezone.utc) > now_utc:
                        return cand.astimezone(timezone.utc)
                target += timedelta(days=7)
            return candidate.astimezone(timezone.utc)
        candidate = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= local:
            candidate += timedelta(days=1)
        return candidate.astimezone(timezone.utc)
    return None


def estimate_quota_reset(
    exc_text: str, rule: str, now: datetime | None = None
) -> tuple[datetime | None, str | None]:
    """실측 에러 파싱 우선, 없으면 선언형 규칙 폴백으로 회복 예상시각을 반환한다."""
    ref = now or datetime.now(timezone.utc)
    from_err = parse_reset_from_error(exc_text, ref)
    if from_err is not None:
        return from_err, "error"
    from_rule = next_reset_from_rule(rule, ref)
    if from_rule is not None:
        return from_rule, "table"
    return None, None


def format_reset_feedback(
    reset_at: datetime | None, source: str | None, now: datetime | None = None
) -> str:
    """offline 응답에 붙일 짧은 회복 예상시각 문자열."""
    if reset_at is None:
        return "reset_at=unknown"
    ref = (now or datetime.now(timezone.utc)).astimezone(KST)
    target = reset_at.astimezone(KST)
    remaining = max(0, int((target - ref).total_seconds()))
    days, rem = divmod(remaining, 86400)
    hours, rem = divmod(rem, 3600)
    mins = max(1, (rem + 59) // 60) if (days == 0 and hours == 0 and remaining > 0) else rem // 60
    if days:
        in_str = f"{days}d{hours}h"
    elif hours:
        in_str = f"{hours}h{mins}m"
    else:
        in_str = f"{mins}m"
    when = target.strftime("%H:%M KST") if target.date() == ref.date() else target.strftime("%Y-%m-%d %H:%M KST")
    suffix = f", src={source}" if source else ""
    return f"reset_at={when}, in={in_str}{suffix}"


class DiscordProfileBridge:
    """봇 하나(프로필 하나)의 Gateway 연결과 메시지 처리를 맡는다."""

    def __init__(
        self,
        *,
        profile_name: str,
        profile_cfg: dict,
        config: DiscordConfig,
        discord_token: str,
        relay_token: str,
        rest: DiscordRestClient | None = None,
        relay: RelayClient | None = None,
        sleep=time.sleep,
        state_path: str | Path | None = None,
    ):
        self.profile_name = profile_name
        self.default_model = str(profile_cfg["default_model"])
        self.allow_slash_model = bool(profile_cfg.get("allow_slash_model", False))
        self.delivery = str(profile_cfg.get("delivery") or "realtime").strip().lower()
        # 프로필별 맥락 참여 override. 없으면 전역 설정을 따른다.
        profile_contextual = profile_cfg.get("contextual_participation")
        self.contextual_participation = profile_contextual if isinstance(profile_contextual, bool) else None
        # 지시자 @everyone에 확인 답장하는 관리자급 프로필만 True로 둔다.
        self.respond_to_everyone = profile_cfg.get("respond_to_everyone") is True
        # 토큰 소진 등으로 답할 수 없는 기간. 지나면 자동으로 풀린다.
        self.disabled_until = parse_disabled_until(profile_cfg.get("disabled_until"))
        # 오프라인 응답 반복 제한. 0이면 매번 답한다.
        raw_cooldown = profile_cfg.get("offline_reply_cooldown_seconds", 600)
        self.offline_reply_cooldown_seconds = (
            min(86400.0, float(raw_cooldown))
            if isinstance(raw_cooldown, (int, float))
            and not isinstance(raw_cooldown, bool)
            and math.isfinite(raw_cooldown)
            and raw_cooldown >= 0
            else 600.0
        )
        # 프로필 전용 오프라인 사유 표시. 공통 코드 분기 없이 설정으로만 쓴다.
        raw_reason = profile_cfg.get("offline_reason")
        self.offline_reason = (
            " ".join(str(raw_reason).split()).replace("@", "")[:120]
            if isinstance(raw_reason, str)
            else ""
        )
        raw_quota_reset = profile_cfg.get("quota_reset")
        self.quota_reset = str(raw_quota_reset).strip() if isinstance(raw_quota_reset, str) else ""
        self._offline_reply_at: dict[str, datetime] = {}
        raw_grace = profile_cfg.get("poll_grace_seconds", 600)
        self.poll_grace_seconds = float(raw_grace) if isinstance(raw_grace, (int, float)) and not isinstance(raw_grace, bool) else 600.0
        # 실제 호출이 offline으로 실패한 뒤 빨강을 유지하는 시간. 0이면 기존 동작.
        raw_hold = profile_cfg.get("backend_unavailable_hold_seconds", 1800)
        self.backend_unavailable_hold_seconds = (
            min(86400.0, float(raw_hold))
            if isinstance(raw_hold, (int, float))
            and not isinstance(raw_hold, bool)
            and math.isfinite(raw_hold)
            and raw_hold >= 0
            else 1800.0
        )
        self.config = config
        self.intents = config.intents_for(profile_cfg)
        self.discord_token = discord_token
        self.rest = rest or DiscordRestClient(discord_token, api_base=config.api_base)
        self.relay = relay or RelayClient(
            config.relay_url,
            relay_token,
            timeout_sec=config.relay_timeout_seconds,
            user_agent=USER_AGENT,
        )
        self._sleep = sleep
        self.my_id = ""
        self.my_username = ""
        self._session_id = ""
        self._resume_url = ""
        self._seq: int | None = None
        self._gateway_url = config.gateway_url
        self._seen_message_ids: dict[str, None] = {}
        self._queue: queue.Queue[dict] = queue.Queue(maxsize=100)
        self._bot_chain: dict[str, int] = {}
        # 채널별 차단 안내 발송 여부. 사람 메시지가 오면 카운터와 함께 초기화한다.
        self._bot_chain_notified: set[str] = set()
        self._my_roles: dict[str, set[str]] = {}
        # 채널별 마지막 확인 메시지 ID. 오프라인 동안 온 대화를
        # 온라인이 됐을 때 이 지점부터 이어서 파악하기 위한 워터마크다.
        self._state_path = Path(state_path) if state_path else None
        self._watermarks: dict[str, str] = self._load_state()
        self._recent: dict[str, list[dict]] = {}
        self._pending_approvals: dict[str, dict] = {}
        self._handled_ext_approvals: set[str] = set()
        self._conn: WebSocketConnection | None = None
        self._busy_count = 0
        # poll 프로필은 릴레이 모델이 없는 외부 에이전트라 disabled_until만으로
        # 판정하고, realtime 프로필은 릴레이 /health 확인 전까지 미정(None)이다.
        self._backend_available: bool | None = True if self.delivery == "poll" else None
        self._backend_hold_until: datetime | None = None
        self._presence_lock = threading.RLock()
        self._presence_send_lock = threading.Lock()
        self._presence_seq = 0
        self._presence_ready = False
        self._presence_status = self._desired_presence()
        self._stop = threading.Event()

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
            except ValueError:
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

    def _handle_ext_approve_interaction(self, data: dict, approval_id: str, decision: str) -> None:
        """외부 승인 버튼(ext_approve:<id>:<yes|no>) 클릭을 검증·기록·답글 처리한다."""
        if decision not in ("yes", "no"):
            return
        member = data.get("member") or {}
        user = member.get("user") or data.get("user") or {}
        user_id = str(user.get("id") or "")
        interaction_id = str(data.get("id") or "")
        token = str(data.get("token") or "")
        if user_id not in self.config.allowed_user_ids:
            log_line(f"[{self.profile_name}] ext_approve rejected user={user_id}")
            return
        if approval_id in self._handled_ext_approvals:
            if interaction_id and token:
                try:
                    self.rest.interaction_callback(interaction_id, token, "이미 처리된 승인 요청입니다.")
                except Exception as exc:
                    log_line(f"[{self.profile_name}] interaction callback error {type(exc).__name__}: {exc}", stream=sys.stderr)
            return
        self._handled_ext_approvals.add(approval_id)
        approved = decision == "yes"
        label = "승인됨" if approved else "거절됨"
        msg = data.get("message") or {}
        channel_id = str(data.get("channel_id") or msg.get("channel_id") or "")
        message_id = str(msg.get("id") or "")
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "profile": self.profile_name,
            "approval_id": approval_id,
            "decision": "approve" if approved else "reject",
            "user_id": user_id,
            "channel_id": channel_id,
            "message_id": message_id,
        }
        approvals_path = (
            self._state_path.with_name("approvals.jsonl")
            if self._state_path
            else Path(__file__).resolve().parent / "approvals.jsonl"
        )
        try:
            approvals_path.parent.mkdir(parents=True, exist_ok=True)
            with approvals_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as exc:
            log_line(f"[{self.profile_name}] ext_approve log write error {type(exc).__name__}: {exc}", stream=sys.stderr)
        log_line(f"[{self.profile_name}] ext_approve {label} id={approval_id} user={user_id}")
        if interaction_id and token:
            try:
                self.rest.interaction_update_components(
                    interaction_id, token, ext_approve_components(approval_id, disabled=True)
                )
            except Exception as exc:
                log_line(f"[{self.profile_name}] ext_approve button disable error {type(exc).__name__}: {exc}", stream=sys.stderr)
                try:
                    self.rest.interaction_callback(interaction_id, token, f"{label}.")
                except Exception as exc:  # 콜백 재시도 실패는 무시하되 로그는 남김
                    log_line(f"[{self.profile_name}] interaction callback retry failed: {exc}", stream=sys.stderr)
        if channel_id:
            try:
                self.rest.send_message(
                    channel_id,
                    f"[{self.profile_name}] [{label}] id={approval_id}",
                    reply_to=message_id or None,
                    reply_ping=False,
                )
            except Exception as exc:
                log_line(f"[{self.profile_name}] ext_approve reply error {type(exc).__name__}: {exc}", stream=sys.stderr)

    def handle_interaction(self, data: dict) -> None:
        """승인 버튼 클릭을 받아 에이전트에게 결과를 전달한다."""
        custom_id = str((data.get("data") or {}).get("custom_id") or "")
        parts = custom_id.split(":")
        if len(parts) == 3 and parts[0] == "ext_approve":
            self._handle_ext_approve_interaction(data, parts[1], parts[2])
            return
        if len(parts) != 3 or parts[0] != "approve":
            return
        approval_id, decision = parts[1], parts[2]
        member = data.get("member") or {}
        user = member.get("user") or data.get("user") or {}
        user_id = str(user.get("id") or "")
        interaction_id = str(data.get("id") or "")
        token = str(data.get("token") or "")
        pending = self._pending_approvals.pop(approval_id, None)
        if user_id not in self.config.allowed_user_ids:
            log_line(f"[{self.profile_name}] approval rejected user={user_id}")
            return
        if pending is None:
            if interaction_id and token:
                self.rest.interaction_callback(interaction_id, token, "이미 처리된 승인 요청입니다.")
            return
        if self._is_disabled():
            until = self.disabled_until
            until_text = (
                until.astimezone().strftime("%Y-%m-%d %H:%M %Z") if until else "-"
            )
            self._refresh_presence()
            self.rest.send_message(
                pending["channel_id"],
                self._offline_text(pending["model"], f"disabled_until={until_text}"),
            )
            self._mark_offline_reply(pending["channel_id"])
            return
        approved = decision == "yes"
        label = "허락" if approved else "취소"
        log_line(f"[{self.profile_name}] approval {label} id={approval_id} user={user_id}")
        if interaction_id and token:
            try:
                self.rest.interaction_callback(interaction_id, token, f"{label}했습니다.")
            except Exception as exc:
                log_line(f"[{self.profile_name}] interaction callback error {type(exc).__name__}: {exc}", stream=sys.stderr)
        prompt = (
            f"[Approval result] The user {'approved' if approved else 'rejected'}: "
            f"{pending['question']}\n"
            + ("Continue with the approved action." if approved else "Do not do it. Explain what you will do instead.")
        )
        self._busy_start()
        try:
            reply_text = self._relay_call_queued(pending["model"], prompt)
            if pending["model"] == self.default_model:
                self._record_backend_success()
        except Exception as exc:
            reply_text = offline_reply(exc, self.profile_name, pending["model"])
            if "offline" in reply_text:
                exc_reason = offline_reason_of(exc)
                effective_reason = self.offline_reason or exc_reason
                if effective_reason in ("quota", "rate_limited"):
                    reset_at, _ = estimate_quota_reset(str(exc), self.quota_reset)
                    self._apply_quota_backoff(reset_at)
                reply_text = self._offline_text(pending["model"], reason=exc_reason, exc_text=str(exc))
            if pending["model"] == self.default_model:
                self._record_backend_failure("offline" in reply_text)
        try:
            cleaned, approve_question = extract_approve(reply_text)
            components = None
            if approve_question:
                new_id = uuid.uuid4().hex[:16]
                self._pending_approvals[new_id] = {**pending, "question": approve_question}
                cleaned = (cleaned + f"\n승인 요청: {approve_question}").strip()
                components = approve_components(new_id)
            self.rest.send_message(pending["channel_id"], cleaned, components=components)
            if cleaned.startswith(f"[{self.profile_name}] offline"):
                self._mark_offline_reply(pending["channel_id"])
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

    # -- Gateway 연결 ------------------------------------------------------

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


# ---------------------------------------------------------------------------
# 실행 진입점
# ---------------------------------------------------------------------------


def load_bridges(
    config: DiscordConfig, relay_token: str, profile_name: str = "all"
) -> tuple[list[tuple[str, DiscordProfileBridge]], list[str]]:
    """토큰 있는 프로필 전부로 브리지를 만든다. 토큰 없는 프로필은 건너뛴다."""
    names = list(config.profiles) if profile_name == "all" else [profile_name]
    bridges: list[tuple[str, DiscordProfileBridge]] = []
    skipped: list[str] = []
    for name in names:
        if name not in config.profiles:
            raise ValueError(f"Unknown profile: {name}")
        prof = config.profiles[name]
        try:
            token = profile_token(prof, default_env=f"DISCORD_{name.upper()}_TOKEN")
        except ValueError:
            if profile_name != "all":
                raise
            skipped.append(name)
            continue
        bridges.append(
            (
                name,
                DiscordProfileBridge(
                    profile_name=name,
                    profile_cfg=prof,
                    config=config,
                    discord_token=token,
                    relay_token=relay_token,
                    state_path=(
                        Path(config.state_dir) / f"state-{name}.json"
                        if config.state_dir
                        else None
                    ),
                ),
            )
        )
    return bridges, skipped


def check_config(config_path: str | Path) -> int:
    """설정을 검증하고 프로필·토큰 유무·인텐트·권한을 출력한다."""
    raw = json.loads(Path(config_path).read_text(encoding="utf-8-sig"))
    errors, warnings = validate_config(raw)
    log_line(f"config={config_path}")
    for warning in warnings:
        log_line(f"warning: {warning}", stream=sys.stderr)
    if errors:
        for error in errors:
            log_line(f"error: {error}", stream=sys.stderr)
        return 1
    config = DiscordConfig(raw)
    log_line(f"relay_url={config.relay_url} api_base={config.api_base}")
    log_line(
        f"respond_to_all={config.respond_to_all_channel_messages} "
        f"invite_permissions={INVITE_PERMISSIONS}"
    )
    log_line(
        f"allowed_users={len(config.allowed_user_ids)} "
        f"allowed_guilds={len(config.allowed_guild_ids)} "
        f"allowed_bots={len(config.allowed_bot_ids)} "
        f"allowed_channels={len(config.allowed_channel_ids)} "
        f"bot_chain_limit={config.bot_chain_limit}"
    )
    for name, prof in config.profiles.items():
        token_env = str(prof.get("token_env") or f"DISCORD_{name.upper()}_TOKEN")
        present = bool(os.environ.get(token_env, "").strip())
        app_id = str(prof.get("application_id") or "").strip()
        log_line(
            f"profile={name} model={prof.get('default_model')} intents={config.intents_for(prof)} token_env={token_env} "
            f"token_present={present} application_id={app_id or '-'}"
        )
    log_line("config ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Discord <-> OpenAgentRelay bridge")
    parser.add_argument(
        "--profile",
        default="all",
        help="Profile name from config JSON, or 'all' for every profile with a token (default)",
    )
    parser.add_argument("--config", default="config.json", help="Path to config JSON")
    parser.add_argument(
        "--check-config", action="store_true", help="Validate config and exit"
    )
    parser.add_argument(
        "--log-file",
        default="",
        help="Append log lines to this file as well (for scheduled-task runs)",
    )
    parser.add_argument(
        "--invite-url",
        metavar="APPLICATION_ID",
        help="Print the least-privilege bot invite URL for an application ID and exit",
    )
    args = parser.parse_args(argv)

    if args.invite_url:
        try:
            print(invite_url(args.invite_url))
        except ValueError as exc:
            log_line(str(exc), stream=sys.stderr)
            return 1
        return 0
    if args.check_config:
        return check_config(args.config)

    config = load_config(args.config)
    if not config.state_dir:
        config.state_dir = str(Path(args.config).resolve().parent)
    relay_token = relay_token_from_config(config.raw)
    bridges, skipped = load_bridges(config, relay_token, args.profile)
    if skipped:
        log_line(f"skipped profiles without token: {', '.join(skipped)}")
    if not bridges:
        log_line("no profile has a token; nothing to run", stream=sys.stderr)
        return 1
    if not config.allowed_user_ids and not config.allowed_bot_ids:
        log_line(
            "warning: allowed_user_ids and allowed_bot_ids are empty; "
            "nobody will be answered, rejected sender IDs are logged",
            stream=sys.stderr,
        )

    if args.log_file:
        set_log_file(args.log_file)
    names = ", ".join(name for name, _ in bridges)
    log_line(f"running profiles={names}")
    results: dict[str, int] = {}

    def run_profile(name: str, bridge: DiscordProfileBridge) -> None:
        results[name] = bridge.run_forever()
        if results[name] != 0:
            # 한 프로필이 죽어도 나머지는 계속 돈다. 토큰만 있고 인텐트가
            # 꺼진 봇 하나 때문에 전체가 멈추면 안 된다.
            log_line(f"[{name}] fatal exit, other profiles keep running", stream=sys.stderr)

    threads = [
        threading.Thread(target=run_profile, args=(name, bridge), name=name, daemon=True)
        for name, bridge in bridges
    ]
    for thread in threads:
        thread.start()
    try:
        for thread in threads:
            thread.join()
    except KeyboardInterrupt:
        log_line("stopping")
        for _, bridge in bridges:
            bridge.stop()
    return 1 if any(code != 0 for code in results.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
