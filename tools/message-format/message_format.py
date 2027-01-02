"""공용 메시지 양식 모듈.

외부 채널(Discord·Slack·Telegram·MCP 채팅 등)로 나가는 메시지의 발신 접두사,
오류·오프라인 답글, 긴 메시지 분할과 절단 정책을 한곳에 모은다.
표준 라이브러리만 쓰며, `tools/silent-hub/`의 구현도 이 모듈을 쓴다.
"""

from __future__ import annotations

import re

DEFAULT_SENDER_NAME = "Pickle"
DEFAULT_SENDER_PREFIX = "[Pickle] "
# 채널 공지 예외 양식(.silent/rules/agents/pickle.md: `[공지] <제목>` 우선).
NOTICE_PREFIX = "[공지] "
DEFAULT_TRUNCATION_MARKER = "\n...[truncated]"
DEFAULT_ERROR_DETAIL_LIMIT = 300
# 외부 채널로 보내면 안 되는 방송 멘션 태그(.silent/rules/team-member-guide.md: `@everyone`·`@here` 금지).
# 대소문자 구분 없이 찾으며 Discord 원시 표기(`<!everyone>`)와 Slack 방송 멘션도 함께 막는다.
FORBIDDEN_TAGS = ("@everyone", "@here", "@channel", "@all", "<!everyone>", "<!here>")
# 코드 펜스를 닫고 다시 열 때 드는 최대 글자 수("```\n" + "\n```").
CODE_FENCE_RESERVE = 8
_CODE_FENCE = "```"
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def sender_prefix(agent_name: str) -> str:
    """에이전트 이름을 `[Pickle] ` 형태의 발신 접두사로 만든다."""
    name = " ".join(str(agent_name or "").split()).strip("[] ")
    if not name:
        raise ValueError("agent_name must not be empty")
    return f"[{name}] "


def add_sender_prefix(text: str, prefix: str | None = None) -> str:
    """외부 발신 메시지 맨 앞에 발신 접두사를 한 번만 붙인다.

    - prefix를 주지 않으면 `[Pickle] `를 쓴다.
    - prefix는 앞뒤 공백을 정리하고 뒤에 공백을 하나 맞춘다 (`[Muse]` -> `[Muse] `).
    - 빈 본문(공백만 포함)은 접두사를 붙이지 않고 그대로 돌려준다.
    - 이미 같은 접두사로 시작하면 중복으로 붙이지 않는다.
    """
    if not text or not text.strip():
        return text or ""
    body = text.lstrip()
    if prefix is None:
        normalized = DEFAULT_SENDER_PREFIX
    else:
        stripped = str(prefix).strip()
        normalized = f"{stripped} " if stripped else ""
    if not normalized:
        return body
    if body.startswith(normalized.rstrip()):
        return body
    return normalized + body


def outbound_violations(
    text: str,
    *,
    prefix: str | None = DEFAULT_SENDER_PREFIX,
    forbidden_tags: tuple[str, ...] = FORBIDDEN_TAGS,
) -> list[str]:
    """외부 발신 메시지가 양식 표준을 어기는 항목을 돌려준다.

    - prefix를 주면 본문이 `[Pickle] ` 같은 발신 접두사로 시작해야 한다.
      채널 공지 예외(`[공지] <제목>`)는 접두사 누락으로 보지 않는다. 빈 본문도 제외.
    - prefix=None이면 접두사 검사를 하지 않는다.
    - forbidden_tags가 본문에 하나라도 있으면 `forbidden_tag:<태그>`를 남긴다(대소문자 무시).
    돌려주는 값이 빈 목록이면 표준을 지킨 메시지다.
    """
    violations: list[str] = []
    raw = text or ""
    body = raw.lstrip()
    if prefix and body.strip():
        expected = str(prefix).strip()
        allowed = (expected, NOTICE_PREFIX) if expected else (NOTICE_PREFIX,)
        if not any(body.startswith(tag.rstrip()) for tag in allowed):
            violations.append("missing_prefix")
    lowered = raw.lower()
    seen: set[str] = set()
    for tag in forbidden_tags or ():
        key = str(tag).lower()
        if key and key in lowered and key not in seen:
            seen.add(key)
            violations.append(f"forbidden_tag:{tag}")
    return violations


def split_message(
    text: str,
    limit: int,
    *,
    boundary: str = "newline",
    keep_code_fences: bool = False,
    reserve: int | None = None,
    drop_blank: bool = True,
) -> list[str]:
    """긴 메시지를 limit(문자 수) 이하 조각으로 나눈다.

    boundary:
      - "newline": 줄바꿈에서 끊고, 없으면 limit에서 자른다.
      - "word": 줄바꿈 → 공백 순으로 끊을 자리를 찾고, 둘 다 없으면 limit에서 자른다.
    keep_code_fences=True면 코드 펜스가 조각 사이에서 열린 채 끝나지 않도록
    닫고 다시 연다. reserve를 주지 않으면 keep_code_fences=True일 때 8,
    아니면 0만큼 여유를 두고 자른다(0을 명시하면 여유 없이 자른다).
    drop_blank=True면 공백만 있는 조각과 빈 텍스트를 버린다.
    limit이 0 이하면 ValueError.
    """
    if limit <= 0:
        raise ValueError("limit must be positive")
    if boundary not in ("newline", "word"):
        raise ValueError(f"unknown boundary: {boundary}")
    if reserve is None:
        reserve = CODE_FENCE_RESERVE if keep_code_fences else 0
    if reserve < 0:
        raise ValueError("reserve must not be negative")
    if reserve >= limit:
        raise ValueError("reserve must be smaller than limit")
    if not text or (drop_blank and not text.strip()):
        return []

    effective = limit - reserve
    remaining = text
    chunks: list[str] = []
    while len(remaining) > effective:
        # newline은 limit 위치의 줄바꿈까지 끊을 자리로 본다(그 줄바꿈은 버림).
        window_end = effective + 1 if boundary == "newline" else effective
        cut = _find_cut(remaining[:window_end], boundary, effective)
        if cut is None:
            chunks.append(remaining[:effective])
            remaining = remaining[effective:]
        elif boundary == "word":
            chunks.append(remaining[:cut].rstrip())
            remaining = remaining[cut:].lstrip("\n ")
        else:
            chunks.append(remaining[:cut])
            remaining = remaining[cut + 1 :]
    if drop_blank:
        if remaining.strip():
            chunks.append(remaining)
        chunks = [chunk for chunk in chunks if chunk.strip()]
    elif remaining:
        chunks.append(remaining)
    if keep_code_fences:
        _balance_code_fences(chunks)
    return chunks


def _find_cut(window: str, boundary: str, width: int) -> int | None:
    """window 안에서 끊을 위치를 돌려준다. 자를 자리가 없으면 None(강제 절단)."""
    cut = window.rfind("\n")
    if boundary == "newline":
        return cut if cut > 0 else None
    if cut < width // 2:
        cut = window.rfind(" ")
        if cut < width // 2:
            return None
    return cut if cut > 0 else None


def _balance_code_fences(chunks: list[str]) -> None:
    """조각 중간에서 코드 펜스가 끊기면 조각마다 펜스를 닫고 다시 연다."""
    in_fence = False
    for index, chunk in enumerate(chunks):
        if in_fence:
            chunk = _CODE_FENCE + "\n" + chunk
        if chunk.count(_CODE_FENCE) % 2 == 1:
            chunk = chunk + "\n" + _CODE_FENCE
            in_fence = True
        else:
            in_fence = False
        chunks[index] = chunk


def truncate_text(
    text: str,
    limit: int,
    *,
    marker: str = DEFAULT_TRUNCATION_MARKER,
    unit: str = "chars",
) -> str:
    """text가 limit을 넘으면 잘라내고 끝에 marker를 붙인다.

    unit="chars"는 문자(코드포인트) 수, "bytes"는 UTF-8 바이트 수 기준이다.
    marker는 한도에 포함하지 않는다. 바이트 경계에서 잘린 UTF-8 문자는 버려
    유효한 문자열만 남긴다.
    """
    if limit <= 0:
        raise ValueError("limit must be positive")
    if unit == "chars":
        if len(text) <= limit:
            return text
        return text[:limit] + marker
    if unit == "bytes":
        raw = text.encode("utf-8", errors="replace")
        if len(raw) <= limit:
            return text
        return raw[:limit].decode("utf-8", errors="ignore") + marker
    raise ValueError(f"unknown unit: {unit}")


def format_error(
    error: BaseException | str | None = None,
    *,
    sender: str = DEFAULT_SENDER_NAME,
    model: str | None = None,
    message_id: str | int | None = None,
    reason: str | None = None,
    detail_limit: int | None = DEFAULT_ERROR_DETAIL_LIMIT,
    label: str = "error",
    single_line: bool = True,
    truncation_suffix: str = "...",
) -> str:
    """오류·오프라인 답글의 기본 한 줄 형식.

    - reason이 있으면 오프라인 답글: `[kiro] offline (model=kiro, reason=timeout)`
    - 없으면 오류 요약: `[Pickle] error: TimeoutError: timed out (model=..., msg=123)`
    label은 `error` 자리를 바꾼다(예: 기존 채널 문구 `relay error`).
    single_line=True면 예외 본문의 제어문자·줄바꿈을 공백으로 정리한다.
    detail_limit=None이면 본문을 줄이지 않는다.
    """
    name = " ".join(str(sender or "").split()).strip("[] ") or DEFAULT_SENDER_NAME
    model_part = f"model={model}" if model not in (None, "") else ""
    if reason:
        meta = [part for part in (model_part, f"reason={reason}") if part]
        return f"[{name}] offline ({', '.join(meta)})"
    if detail_limit is not None and detail_limit <= 0:
        raise ValueError("detail_limit must be positive")
    meta = [model_part] if model_part else []
    if message_id not in (None, ""):
        meta.append(f"msg={message_id}")
    suffix = f" ({', '.join(meta)})" if meta else ""
    error_type = type(error).__name__ if isinstance(error, BaseException) else "Error"
    if single_line:
        detail = _one_line(error)
        if detail_limit is not None and len(detail) > detail_limit:
            detail = detail[:detail_limit].rstrip() + truncation_suffix
    else:
        detail = "" if error is None else str(error).strip()
        if detail_limit is not None and len(detail) > detail_limit:
            detail = detail[:detail_limit] + truncation_suffix
    label_text = " ".join(str(label or "").split()) or "error"
    head = f"[{name}] {label_text}: {error_type}"
    if detail:
        head += f": {detail}"
    return head + suffix


def _one_line(value: object) -> str:
    """값을 제어문자 없는 한 줄 문자열로 정리한다."""
    if value is None:
        return ""
    cleaned = _CONTROL_RE.sub(" ", str(value))
    return " ".join(cleaned.split())
