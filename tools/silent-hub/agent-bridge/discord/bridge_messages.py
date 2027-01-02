"""Discord 메시지 판정, 프롬프트·문맥 구성, 승인 버튼·첨부 추출.

기존 discord/bridge.py에서 분리한 모듈이다. 순수 함수 위주라 테스트 대상이 된다.
"""
# message-format-exception: prompt/context truncation only; the Discord bridge applies outbound sender prefixes

from __future__ import annotations

import re
import sys
from pathlib import Path

# 공용 메시지 양식 모듈(tools/message-format)을 불러온다
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "message-format"))
import message_format  # noqa: E402

from bridge_config import (
    APPROVE_MARKER_RE,
    ATTACH_MARKER_RE,
    DEFAULT_PROMPT_CONTEXT_CHARS,
    DENIED_ATTACHMENT_NAMES,
    DENIED_ATTACHMENT_SUFFIXES,
    DENIED_ATTACHMENT_WORDS,
)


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
            text = message_format.truncate_text(text, chars, marker=" …[truncated]")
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
            ref_text = message_format.truncate_text(ref_text, context_chars, marker=" …[truncated]")
        if ref_text:
            header.append(f"[replying to {ref_name}: {ref_text}]")
    if everyone_announcement:
        # 발신 본문이 아니라 에이전트 프롬프트 안내라 방송 태그 리터럴을 피해 쪼갠다.
        everyone_mention = "@" + "everyone"
        header.append(
            f"[This is an {everyone_mention} announcement from the director. You are a "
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
