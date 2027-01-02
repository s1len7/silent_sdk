"""Discord 채널 운영 자동화: 일일 백업·아카이브·새 채널 생성.

절대 원칙:
- 기존 채널과 메시지는 삭제하지 않는다. 삭제용 HTTP DELETE는 구현하지 않는다.
- 기본값은 드라이런이다. `--apply`를 준 경우에만 이름 변경·생성·게시·고정이 일어난다.
- 봇 토큰은 환경변수나 토큰 파일에서만 읽고, 로그·콘솔·에러 메시지에 남기지 않는다.
- 로그는 공용 `tools/silent-log/silent_log.py`(logfmt 파일 + 콘솔 표시)를 쓴다. 벤더 사본은 두지 않는다.

회전 조건: 백업 기준(cutoff) 이후 메시지가 200건 초과이거나, 채널 생성 후 7일 경과.
회전 시 순서: 새 채널 생성 → 원래 채널을 archive-YYYY-MM-<이름>으로 이름 변경(삭제 없음)
→ 새 채널에 [공지] 게시 후 고정. 같은 이름의 새 채널이 이미 있으면 새로 만들지 않는다(멱등).

버전: 2026.12.26.1
원본: https://github.com/s1len7/silent_sdk/blob/main/tools/channel-ops/channel_ops.py
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

# 공용 로그 모듈을 우선한다(벤더 사본 없음). 도구가 저장소 밖으로 복사되면 경로를 찾을 수 없어
# 조용히 다른 모듈을 쓰지 않고 바로 실패하게 둔다.
_SHARED_LOG_FILE = Path(__file__).resolve().parents[1] / "silent-log" / "silent_log.py"
if not _SHARED_LOG_FILE.is_file():
    raise FileNotFoundError(f"shared log module not found: {_SHARED_LOG_FILE} (run inside the repo)")
sys.path.insert(0, str(_SHARED_LOG_FILE.parent))
import silent_log  # noqa: E402

VERSION = "2026.12.26.1"
API_VERSION = "10"
API_BASE = f"https://discord.com/api/v{API_VERSION}"
USER_AGENT = f"silent-sdk-channel-ops/{VERSION}"
SNOWFLAKE_EPOCH = dt.datetime(2015, 1, 1, tzinfo=dt.timezone.utc)

DEFAULT_MAX_MESSAGES = 200
DEFAULT_MAX_DAYS = 7
DEFAULT_PAGE_SIZE = 100
DEFAULT_MAX_PAGES = 200  # 백업 상한: 200페이지(2만 건)까지만 조회해 호출 폭주를 막는다.
DEFAULT_TIMEOUT = 20.0
MAX_RETRIES = 3
MAX_SLEEP = 60.0  # 429 대기 상한(초). 전역 제한이 길면 즉시 실패시키는 편이 안전하다.
_ARCHIVE_PREFIX = "archive-"


def _kst_timezone() -> dt.tzinfo:
    """한국 시간대. Windows처럼 tz 데이터베이스가 없으면 고정 UTC+9로 대체한다."""
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo("Asia/Seoul")
    except (ImportError, KeyError):  # tz 데이터베이스가 없는 환경(Windows 등)은 고정 UTC+9로 대체한다.
        return dt.timezone(dt.timedelta(hours=9), "KST")


KST = _kst_timezone()


def now_kst() -> dt.datetime:
    return dt.datetime.now(KST)


def _parse_timestamp(value: str) -> dt.datetime:
    """Discord가 주는 ISO 8601 시각을 시간대 있는 datetime으로 바꾼다."""
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def _snowflake_time(value: Any) -> dt.datetime | None:
    """Discord 스노우플레이크 ID에 박힌 생성 시각을 UTC로 돌려준다.

    채널 객체에 생성 시각이 없을 수 있어 ID에서 계산한다(ID는 2015-01-01 이후 시각 포함).
    """
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return dt.datetime.fromtimestamp((number >> 22) + 1420070400, tz=dt.timezone.utc)


def _fmt_kst(value: dt.datetime | None) -> str:
    if value is None:
        return "unknown"
    return value.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S KST")


class ChannelOpsError(RuntimeError):
    """채널 운영 오류의 공통 부모."""


class ChannelOpsAuthError(ChannelOpsError):
    """401: 봇 토큰이 없거나 권한이 없는 토큰."""


class PermissionDenied(ChannelOpsError):
    """403: 채널 관리(Manage Channels)·메시지 관리(Manage Messages) 권한 부족."""

    def __init__(self, method: str, path: str, detail: str = "") -> None:
        self.method = method
        self.path = path
        suffix = f" ({detail})" if detail else ""
        super().__init__(f"403 permission denied: {method} {path}{suffix}")


class ChannelNameTaken(ChannelOpsError):
    """400: 이름 변경이나 생성이 거부됨(이름 충돌·권한 등)."""


class ChannelNotFound(ChannelOpsError):
    """404: 채널이나 길드가 없음."""


class RateLimited(ChannelOpsError):
    """429: 재시도 한도를 다 썼다."""


# ---------------------------------------------------------------------------
# 비밀값 마스킹
# ---------------------------------------------------------------------------

_MASK = "[REDACTED]"
_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    # 개인키 블록은 통째로 지운다.
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    # Bearer 토큰
    ("bearer", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]{20,}={0,2}")),
    # Discord 봇 토큰(버전·주체·식별자 3부분)
    ("discord-bot-token", re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{20,}(?![A-Za-z0-9_-])")),
    # AWS 액세스 키, GitHub·Slack 토큰
    ("cloud-token", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    # URL 쿼리 비밀번호(token=...&...)
    ("url-secret", re.compile(r"(?i)\b([?&](?:token|access_token|key|secret|sig|signature|password|code)=)[^&\s\"'#]+")),
    # 키=값 형태의 대입문
    ("assignment", re.compile(
        r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|client[_-]?secret)\b"
        r"(\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s&,;}\]]+)"
    )),
)


class SecretMasker:
    """비밀값 패턴을 `[REDACTED]`로 바꾼다. 값만 바꾸고 키·구조는 남긴다."""

    def mask(self, text: str) -> str:
        if not text:
            return text
        out = text
        for _, pattern in _SECRET_PATTERNS:
            out = pattern.sub(_MASK, out)
        return out

    def mask_dict(self, value: Any) -> Any:
        """딕셔너리·리스트를 재귀적으로 훑어 문자열 값만 마스킹한다."""
        if isinstance(value, str):
            return self.mask(value)
        if isinstance(value, list):
            return [self.mask_dict(item) for item in value]
        if isinstance(value, dict):
            return {key: self.mask_dict(item) for key, item in value.items()}
        return value


_MASKER = SecretMasker()


# ---------------------------------------------------------------------------
# Discord 객체
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Channel:
    """글자 ID(문자열)로 다루는 채널. Discord ID는 숫자지만 앞자리 0 손실을 막는다."""

    id: str
    name: str
    guild_id: str
    category_id: str | None
    created_at: dt.datetime | None

    @classmethod
    def from_api(cls, raw: dict) -> "Channel":
        created = None
        for key in ("created_at", "created_timestamp"):
            value = raw.get(key)
            if isinstance(value, str):
                try:
                    created = _parse_timestamp(value)
                    break
                except ValueError:
                    created = None
        if created is None:
            created = _snowflake_time(raw.get("id"))
        parent = raw.get("parent_id")
        return cls(
            id=str(raw["id"]),
            name=str(raw.get("name") or "unnamed"),
            guild_id=str(raw.get("guild_id") or ""),
            category_id=str(parent) if parent else None,
            created_at=created,
        )

    @property
    def is_archived(self) -> bool:
        return self.name.startswith(_ARCHIVE_PREFIX)


@dataclass(frozen=True)
class Message:
    id: str
    channel_id: str
    author_id: str
    author_name: str
    content: str
    timestamp: dt.datetime
    attachments: tuple[dict, ...]
    embeds: tuple[dict, ...]

    @classmethod
    def from_api(cls, raw: dict, channel_id: str) -> "Message":
        author = raw.get("author") or {}
        name = author.get("global_name") or author.get("username") or "unknown"
        return cls(
            id=str(raw["id"]),
            channel_id=channel_id,
            author_id=str(author.get("id") or ""),
            author_name=str(name),
            content=_message_text(raw),
            timestamp=_parse_timestamp(raw["timestamp"]),
            attachments=tuple(raw.get("attachments") or ()),
            embeds=tuple(raw.get("embeds") or ()),
        )


def _message_text(raw: dict) -> str:
    """내용이 비어도 임베드·첨부만 있으면 요약문을 만들어 백업에서 사라지지 않게 한다."""
    content = raw.get("content") or ""
    if content.strip():
        return content
    parts: list[str] = []
    for embed in raw.get("embeds") or []:
        if embed.get("title"):
            parts.append(str(embed["title"]))
        if embed.get("description"):
            parts.append(str(embed["description"]))
    for attachment in raw.get("attachments") or []:
        parts.append(f"[첨부: {attachment.get('filename') or 'file'}]")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Discord REST 클라이언트 (표준 라이브러리만 사용)
# ---------------------------------------------------------------------------


class DiscordClient:
    """필요한 최소 엔드포인트만 감싼다. 삭제 메서드는 의도적으로 없다."""

    def __init__(
        self,
        token: str,
        *,
        base_url: str = API_BASE,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = MAX_RETRIES,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._token = token
        self._base_url = base_url
        self._timeout = timeout
        self._max_retries = max_retries
        self._sleep = sleep
        self.requests: list[dict[str, str]] = []  # 테스트·감사용 경로 기록(토큰 없음)

    # 공개 메서드 --------------------------------------------------------
    def get_channel(self, channel_id: str) -> dict:
        return self._request("GET", f"/channels/{channel_id}")

    def list_channels(self, guild_id: str) -> list[dict]:
        raw = self._request("GET", f"/guilds/{guild_id}/channels")
        return raw if isinstance(raw, list) else []

    def list_messages(
        self, channel_id: str, *, limit: int = DEFAULT_PAGE_SIZE, before: str | None = None
    ) -> list[dict]:
        params: dict[str, Any] = {"limit": limit}
        if before:
            params["before"] = before
        raw = self._request("GET", f"/channels/{channel_id}/messages", params=params)
        return raw if isinstance(raw, list) else []

    def rename_channel(self, channel_id: str, name: str) -> dict:
        return self._request("PATCH", f"/channels/{channel_id}", json_body={"name": name})

    def create_channel(
        self,
        guild_id: str,
        name: str,
        *,
        parent_id: str | None = None,
        permission_overwrites: Sequence[dict] | None = None,
    ) -> dict:
        body: dict[str, Any] = {"name": name, "type": 0}  # 0 = GUILD_TEXT
        if parent_id:
            body["parent_id"] = parent_id
        if permission_overwrites:
            body["permission_overwrites"] = list(permission_overwrites)
        return self._request("POST", f"/guilds/{guild_id}/channels", json_body=body)

    def post_message(self, channel_id: str, content: str) -> dict:
        return self._request("POST", f"/channels/{channel_id}/messages", json_body={"content": content})

    def pin_message(self, channel_id: str, message_id: str) -> dict:
        return self._request("PUT", f"/channels/{channel_id}/pins/{message_id}")

    # 내부 ---------------------------------------------------------------
    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict | None = None,
    ) -> Any:
        url = self._base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params, doseq=True)
        data = None
        headers = {
            "Authorization": f"Bot {self._token}",
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        if json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"

        attempt = 0
        while True:
            attempt += 1
            self.requests.append({"method": method, "path": path})
            request = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=self._timeout) as response:
                    body = response.read()
                    return json.loads(body) if body else None
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode("utf-8", "replace")
                detail = _MASKER.mask(raw)
                if exc.code == 429:
                    retry_after = _retry_after(exc, detail)
                    if attempt <= self._max_retries:
                        silent_log.log(
                            "debug",
                            "rate limited, retrying",
                            method=method,
                            path=path,
                            attempt=attempt,
                            retry_after=round(retry_after, 2),
                        )
                        self._sleep(min(retry_after, MAX_SLEEP))
                        continue
                    raise RateLimited(
                        f"429 after {self._max_retries} retries: {method} {path} "
                        f"(retry_after={retry_after:.2f}s)"
                    ) from None
                if exc.code == 401:
                    raise ChannelOpsAuthError(
                        f"401 unauthorized: check bot token ({method} {path})"
                    ) from None
                if exc.code == 403:
                    raise PermissionDenied(method, path, _short(detail)) from None
                if exc.code == 404:
                    raise ChannelNotFound(f"404 not found: {method} {path}") from None
                if exc.code == 400:
                    raise ChannelNameTaken(
                        f"400 rejected: {method} {path} ({_short(detail)})"
                    ) from None
                raise ChannelOpsError(
                    f"HTTP {exc.code}: {method} {path} ({_short(detail)})"
                ) from None
            except urllib.error.URLError as exc:
                raise ChannelOpsError(
                    f"network error: {method} {path} ({exc.reason})"
                ) from None


def _retry_after(exc: urllib.error.HTTPError, detail: str) -> float:
    """429 본문의 retry_after(초)를 먼저 읽고, 없으면 Retry-After 헤더를 쓴다."""
    try:
        payload = json.loads(detail)
        value = float(payload.get("retry_after"))
        if value >= 0:
            return value
    except (ValueError, TypeError, json.JSONDecodeError, AttributeError) as err:
        silent_log.log("debug", "429 body retry_after parse failed; trying Retry-After header", error=str(err))
    header = exc.headers.get("Retry-After") if exc.headers else None
    try:
        return max(0.0, float(header or 0))
    except ValueError as err:
        silent_log.log("debug", "Retry-After header parse failed; using 1.0s", error=str(err))
        return 1.0


def _short(text: str, limit: int = 200) -> str:
    """에러 메시지용 짧은 요약. 개행·제어문자를 지운다."""
    flat = " ".join(text.split())
    return flat[:limit] + ("..." if len(flat) > limit else "")


# ---------------------------------------------------------------------------
# 백업
# ---------------------------------------------------------------------------


@dataclass
class BackupResult:
    json_path: Path
    md_path: Path
    message_count: int


def fetch_since(
    client: DiscordClient,
    channel_id: str,
    cutoff: dt.datetime,
    *,
    page_size: int = DEFAULT_PAGE_SIZE,
    max_pages: int = DEFAULT_MAX_PAGES,
) -> tuple[list[Message], bool]:
    """cutoff 이후 메시지를 최신부터 모아 오래된 순서로 돌려준다.

    반환: (메시지 목록, 더 있을 수 있는지 여부). cutoff 이전 메시지를 만나면 멈춘다.
    """
    collected: list[Message] = []
    before: str | None = None
    pages = 0
    truncated = False
    while pages < max_pages:
        pages += 1
        page = client.list_messages(channel_id, limit=page_size, before=before)
        if not page:
            break
        hit_cutoff = False
        for raw in page:
            message = Message.from_api(raw, channel_id)
            if message.timestamp < cutoff:
                hit_cutoff = True
                break
            collected.append(message)
        if hit_cutoff or len(page) < page_size:
            break
        before = str(page[-1]["id"])
    else:
        truncated = True  # max_pages에 닿아 더 남아 있을 수 있다.
    return list(reversed(collected)), truncated


def _safe_stem(name: str, limit: int = 80) -> str:
    """파일 이름에 안전한 문자로 바꾼다(경로 구분자·예약 문자 차단)."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-") or "channel"
    return cleaned[:limit]


def _fence(text: str) -> str:
    """내용 안에 같은 종류의 백틱이 있어도 깨지지 않는 펜스를 고른다."""
    longest = max((len(match) for match in re.findall(r"`+", text)), default=0)
    return "`" * max(3, longest + 1)


def _atomic_write(path: Path, text: str) -> None:
    """임시 파일에 쓰고 바꿔치기해 반쯤 쓴 파일이 남지 않게 한다."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _message_dict(message: Message) -> dict:
    return {
        "id": message.id,
        "author_id": message.author_id,
        "author_name": _MASKER.mask(message.author_name),
        "timestamp": message.timestamp.isoformat(),
        "content": _MASKER.mask(message.content),
        "attachments": [_MASKER.mask_dict(item) for item in message.attachments],
        "embeds": [_MASKER.mask_dict(item) for item in message.embeds],
    }


def write_backup(
    channel: Channel,
    messages: Sequence[Message],
    cutoff: dt.datetime,
    archive_dir: Path,
    now: dt.datetime,
) -> BackupResult:
    """JSON(원본 구조)과 Markdown(사람용) 백업을 함께 저장한다. 경로는 tmp/ 아래다."""
    archive_dir.mkdir(parents=True, exist_ok=True)
    stamp = now.astimezone(KST).strftime("%Y-%m-%d")
    stem = _safe_stem(f"{stamp}-{channel.name}")
    json_path = archive_dir / f"{stem}.json"
    md_path = archive_dir / f"{stem}.md"

    payload = {
        "schema": "channel-archive/1",
        "generated_at": now.isoformat(),
        "cutoff": cutoff.isoformat(),
        "channel": {
            "id": channel.id,
            "name": channel.name,
            "guild_id": channel.guild_id,
            "category_id": channel.category_id,
            "created_at": channel.created_at.isoformat() if channel.created_at else None,
        },
        "message_count": len(messages),
        "messages": [_message_dict(message) for message in messages],
    }
    _atomic_write(json_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    _atomic_write(md_path, _render_markdown(channel, messages, cutoff, now))
    return BackupResult(json_path, md_path, len(messages))


def _render_markdown(
    channel: Channel, messages: Sequence[Message], cutoff: dt.datetime, now: dt.datetime
) -> str:
    lines = [
        f"# Channel backup: {channel.name}",
        "",
        f"- Channel ID: `{channel.id}`",
        f"- Guild ID: `{channel.guild_id}`",
        f"- Category ID: `{channel.category_id or 'none'}`",
        f"- Created: {_fmt_kst(channel.created_at)}",
        f"- Backup at: {_fmt_kst(now)}",
        f"- Cutoff: {_fmt_kst(cutoff)} (messages at or after this time)",
        f"- Message count: {len(messages)}",
        "",
        "---",
        "",
    ]
    if not messages:
        lines.extend(["(No messages at or after the cutoff.)", ""])
    for message in messages:
        author = _MASKER.mask(message.author_name)
        content = _MASKER.mask(message.content) or "(no content)"
        lines.append(f"## {_fmt_kst(message.timestamp)} · {author} (`{message.author_id}`)")
        lines.append("")
        fence = _fence(content)
        lines.append(fence)
        lines.append(content)
        lines.append(fence)
        if message.attachments:
            names = ", ".join(
                _MASKER.mask(str(item.get("filename") or "file")) for item in message.attachments[:10]
            )
            lines.extend(["", f"Attachments: {names}", ""])
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# 회전 판단·실행
# ---------------------------------------------------------------------------


def needs_rotation(message_count: int, age_days: float, max_messages: int, max_days: int) -> bool:
    """200건 초과 또는 7일 경과면 회전한다(둘 중 하나만 만족해도 참)."""
    return message_count > max_messages or age_days >= max_days


def _rotation_reasons(count: int, age_days: float, cfg: "Config") -> list[str]:
    reasons: list[str] = []
    if count > cfg.max_messages:
        reasons.append(f"messages={count}>{cfg.max_messages}")
    if age_days >= cfg.max_days:
        reasons.append(f"age_days={age_days:.1f}>={cfg.max_days}")
    return reasons


def build_notice(
    channel: Channel,
    archive_name: str,
    new_channel_id: str,
    reasons: Sequence[str],
) -> str:
    """새 채널에 고정할 [공지] 문구. 삭제가 아니라 이름 변경임을 분명히 적는다."""
    now = now_kst()
    stem = _safe_stem(f"{now:%Y-%m-%d}-{channel.name}")
    return (
        f"[공지] 채널 회전 안내 ({now:%Y-%m-%d})\n"
        "\n"
        "이 채널은 운영 회전 조건을 만족해 새 채널로 이전했습니다. "
        "기존 채널과 메시지는 삭제되지 않았습니다.\n"
        "\n"
        f"- 사유: {', '.join(reasons)}\n"
        f"- 이전 채널(보존): {archive_name} (ID {channel.id})\n"
        f"- 이전 채널 링크: https://discord.com/channels/{channel.guild_id}/{channel.id}\n"
        f"- 새 채널 ID: {new_channel_id}\n"
        f"- 백업: {stem}.json / {stem}.md (tmp/channel-archive)\n"
        "\n"
        "새 대화의 시작은 이 채널에서 이어집니다. 이전 채널은 아카이브로 남습니다.\n"
    )


def _read_overwrites(client: DiscordClient, channel: Channel) -> list[dict]:
    """새 채널에 복사할 권한 덮어쓰기(비공개 범위 유지용).

    읽지 못해도 회전은 계속한다(공개 채널이면 덮어쓰기가 비어 있을 뿐).
    """
    try:
        source = client.get_channel(channel.id)
    except ChannelOpsError as exc:
        silent_log.log("warn", "cannot read overwrites; creating without them", name=channel.name, error=str(exc))
        return []
    overwrites = source.get("permission_overwrites") or []
    return overwrites if isinstance(overwrites, list) else []


def rotate_channel(
    client: DiscordClient,
    channel: Channel,
    archive_name: str,
    reasons: Sequence[str],
) -> tuple[str, str, str]:
    """회전 실행. 삭제 호출은 없고, 순서상 실패해도 기존 채널은 남는다.

    반환: (archive_id, new_channel_id, 방식)
    """
    guild_channels = client.list_channels(channel.guild_id)
    same_name = [
        item
        for item in guild_channels
        if item.get("name") == channel.name and str(item.get("id")) != channel.id
    ]
    archive_exists = [
        item
        for item in guild_channels
        if item.get("name") == archive_name and str(item.get("id")) != channel.id
    ]
    if same_name and archive_exists:
        raise ChannelOpsError(
            f"name conflict: '{channel.name}' and '{archive_name}' both exist; manual check needed"
        )
    if same_name:
        # 새 채널이 이미 있다(원래 채널 이름 변경만 실패했을 수 있다). 원래 채널만 아카이브 이름으로 바꾼다.
        client.rename_channel(channel.id, archive_name)
        return channel.id, str(same_name[0]["id"]), "existing new channel"
    if archive_exists:
        raise ChannelOpsError(f"archive name conflict: '{archive_name}' already exists")

    new_channel = client.create_channel(
        channel.guild_id,
        channel.name,
        parent_id=channel.category_id,
        permission_overwrites=_read_overwrites(client, channel),
    )
    client.rename_channel(channel.id, archive_name)
    content = build_notice(channel, archive_name, str(new_channel["id"]), reasons)
    message = client.post_message(str(new_channel["id"]), content)
    client.pin_message(str(new_channel["id"]), str(message["id"]))
    return channel.id, str(new_channel["id"]), "created"


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------


@dataclass
class ChannelReport:
    channel: Channel
    action: str  # ROTATED / BACKUP_ONLY / PLANNED / SKIPPED_ARCHIVED / FAILED
    message_count: int = 0
    age_days: float = 0.0
    archive_id: str | None = None
    new_channel_id: str | None = None
    backup_json: str | None = None
    detail: str = ""


@dataclass
class Config:
    guild_id: str
    channel_ids: list[str] = field(default_factory=list)
    archive_dir: Path = field(default_factory=lambda: _repo_root() / "tmp/channel-archive")
    log_file: Path = field(default_factory=lambda: _repo_root() / "tmp/channel-ops/channel-ops.log")
    base_url: str = API_BASE
    max_messages: int = DEFAULT_MAX_MESSAGES
    max_days: int = DEFAULT_MAX_DAYS
    max_pages: int = DEFAULT_MAX_PAGES
    apply: bool = False
    cutoff: dt.datetime | None = None
    min_level: str = "info"


def _repo_root() -> Path:
    """저장소의 최상위(도구 기준 두 단계 위). 없으면 현재 폴더를 쓴다."""
    return Path(__file__).resolve().parents[2]


def select_channels(raw_channels: Sequence[dict], cfg: Config) -> list[dict]:
    """채널 ID·이름 목록으로 대상을 고른다. 비면 텍스트 채널 전부."""
    if not cfg.channel_ids:
        return [item for item in raw_channels if item.get("type") == 0]
    by_id = {str(item["id"]): item for item in raw_channels if "id" in item}
    by_name: dict[str, list[dict]] = {}
    for item in raw_channels:
        by_name.setdefault(str(item.get("name") or ""), []).append(item)
    picked: list[dict] = []
    missing: list[str] = []
    for item in cfg.channel_ids:
        if item in by_id:
            picked.append(by_id[item])
        elif item in by_name:
            picked.extend(by_name[item])
        else:
            missing.append(item)
    if missing:
        raise ChannelOpsError("channels not found: " + ", ".join(missing))
    seen: set[str] = set()
    unique: list[dict] = []
    for item in picked:
        if str(item["id"]) not in seen:
            seen.add(str(item["id"]))
            unique.append(item)
    return unique


def run(
    cfg: Config,
    client: DiscordClient,
    *,
    now: dt.datetime | None = None,
    apply_mode: bool | None = None,
) -> int:
    """전체 채널 처리 후 종료 코드(0 정상, 1 일부 실패)를 돌려준다."""
    now = (now or now_kst()).astimezone(KST)
    apply_mode = cfg.apply if apply_mode is None else apply_mode
    cutoff = cfg.cutoff or (now.replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=1))

    reports: list[ChannelReport] = []
    targets = select_channels(client.list_channels(cfg.guild_id), cfg)
    silent_log.log(
        "info",
        "run start",
        mode="apply" if apply_mode else "dry-run",
        guild_id=cfg.guild_id,
        targets=len(targets),
        cutoff=cutoff.isoformat(),
    )

    for raw in targets:
        channel = Channel.from_api(raw)
        if channel.is_archived:
            silent_log.log("info", "skip archived channel", name=channel.name)
            reports.append(ChannelReport(channel=channel, action="SKIPPED_ARCHIVED"))
            continue
        try:
            messages, truncated = fetch_since(client, channel.id, cutoff, max_pages=cfg.max_pages)
            backup = write_backup(channel, messages, cutoff, cfg.archive_dir, now)
        except (ChannelOpsError, OSError) as exc:
            silent_log.log("error", "backup failed", name=channel.name, error=str(exc))
            reports.append(ChannelReport(channel=channel, action="FAILED", detail=str(exc)))
            continue

        count = len(messages)
        age = (now - channel.created_at).total_seconds() / 86400 if channel.created_at else 0.0
        if truncated:
            silent_log.log("warn", "backup truncated", name=channel.name, pages=cfg.max_pages)

        if not needs_rotation(count, age, cfg.max_messages, cfg.max_days):
            silent_log.log(
                "info",
                "no rotation",
                name=channel.name,
                messages=count,
                age_days=round(age, 2),
                truncated=str(truncated).lower(),
            )
            reports.append(
                ChannelReport(
                    channel=channel,
                    action="BACKUP_ONLY",
                    message_count=count,
                    age_days=age,
                    backup_json=str(backup.json_path),
                )
            )
            continue

        reasons = _rotation_reasons(count, age, cfg)
        if not apply_mode:
            silent_log.log(
                "info",
                "dry-run: rotation planned",
                name=channel.name,
                messages=count,
                age_days=round(age, 2),
                reasons=";".join(reasons),
                backup=str(backup.json_path),
            )
            reports.append(
                ChannelReport(
                    channel=channel,
                    action="PLANNED",
                    message_count=count,
                    age_days=age,
                    backup_json=str(backup.json_path),
                    detail="; ".join(reasons),
                )
            )
            continue

        archive_name = f"{_ARCHIVE_PREFIX}{now:%Y-%m}-{channel.name}"
        try:
            archive_id, new_id, how = rotate_channel(
                client, channel, archive_name, reasons
            )
        except ChannelOpsError as exc:
            silent_log.log("error", "rotation failed", name=channel.name, error=str(exc))
            reports.append(
                ChannelReport(
                    channel=channel,
                    action="FAILED",
                    message_count=count,
                    age_days=age,
                    backup_json=str(backup.json_path),
                    detail=str(exc),
                )
            )
            continue

        silent_log.log(
            "info",
            "rotated",
            name=channel.name,
            archive_id=archive_id,
            new_id=new_id,
            how=how,
        )
        reports.append(
            ChannelReport(
                channel=channel,
                action="ROTATED",
                message_count=count,
                age_days=age,
                archive_id=archive_id,
                new_channel_id=new_id,
                backup_json=str(backup.json_path),
                detail=how,
            )
        )

    _print_summary(reports, cfg, now, apply_mode)
    return 0 if all(report.action != "FAILED" for report in reports) else 1


def _print_summary(
    reports: Sequence[ChannelReport], cfg: Config, now: dt.datetime, apply_mode: bool
) -> None:
    counts = Counter(report.action for report in reports)
    print(
        f"channel-ops {VERSION} mode={'apply' if apply_mode else 'dry-run'} "
        f"guild={cfg.guild_id} channels={len(reports)} "
        f"rotated={counts.get('ROTATED', 0)} "
        f"backup_only={counts.get('BACKUP_ONLY', 0)} "
        f"planned={counts.get('PLANNED', 0)} "
        f"skipped_archived={counts.get('SKIPPED_ARCHIVED', 0)} "
        f"failed={counts.get('FAILED', 0)}"
    )
    for report in reports:
        extra = ""
        if report.archive_id:
            extra += f" archive_id={report.archive_id}"
        if report.new_channel_id:
            extra += f" new_channel_id={report.new_channel_id}"
        print(
            f"[{report.channel.name}] id={report.channel.id} "
            f"messages={report.message_count} age_days={report.age_days:.1f} "
            f"action={report.action}{extra}"
        )
        if report.detail:
            print(f"  reason: {report.detail}")
    for report in reports:
        if report.action == "ROTATED":
            print(f"NEW_CHANNEL_ID {report.new_channel_id}")
    print(f"backup_dir={cfg.archive_dir} run_at={_fmt_kst(now)}")


# ---------------------------------------------------------------------------
# 설정·CLI
# ---------------------------------------------------------------------------


def _load_env_file(path: str) -> int:
    """KEY=VALUE 파일을 읽어 환경변수에 넣는다(이미 있는 값은 덮어쓰지 않는다).

    반환한 값은 읽은 줄 수다. 주석·빈 줄·`=` 없는 줄은 무시한다.
    """
    try:
        lines = Path(path).expanduser().read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        raise ChannelOpsError(f"cannot read env file: {path}") from None
    loaded = 0
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
            loaded += 1
    return loaded


def _read_token(token_file: str | None) -> str:
    """토큰을 환경변수나 토큰 파일에서 읽는다. 값은 절대 로그에 남기지 않는다."""
    token = (os.environ.get("DISCORD_BOT_TOKEN") or "").strip()
    if not token and token_file:
        try:
            lines = Path(token_file).expanduser().read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            token = stripped.split("=", 1)[1].strip() if "=" in stripped else stripped
            break
    if not token:
        raise ChannelOpsError(
            "bot token not found: set DISCORD_BOT_TOKEN or pass --token-file"
        )
    return token


def _default_archive_dir() -> Path:
    return _repo_root() / "tmp/channel-archive"


def _default_log_file() -> Path:
    return _repo_root() / "tmp/channel-ops/channel-ops.log"


def _parse_date(value: str) -> dt.date:
    try:
        return dt.datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise ChannelOpsError(f"invalid date (YYYY-MM-DD): {value}") from None


def _config_from_args(args: argparse.Namespace) -> Config:
    data: dict[str, Any] = {}
    if args.config:
        path = Path(args.config).expanduser()
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except OSError:
            raise ChannelOpsError(f"cannot read config file: {path}") from None
        except json.JSONDecodeError as exc:
            raise ChannelOpsError(f"invalid JSON in config {path}: {exc.msg}") from None
        if not isinstance(loaded, dict):
            raise ChannelOpsError(f"config must be a JSON object: {path}")
        data = loaded

    guild_id = args.guild_id or data.get("guild_id") or os.environ.get("CHANNEL_OPS_GUILD_ID")
    if not guild_id:
        raise ChannelOpsError(
            "guild id not found: use --guild-id, CHANNEL_OPS_GUILD_ID or config guild_id"
        )

    channel_ids = list(args.channel or data.get("channels") or [])
    if not channel_ids:
        env_ids = os.environ.get("CHANNEL_OPS_CHANNEL_IDS", "")
        channel_ids = [part for part in re.split(r"[,\s]+", env_ids) if part]

    max_messages = args.max_messages or int(data.get("max_messages", DEFAULT_MAX_MESSAGES))
    max_days = args.max_days or int(data.get("max_days", DEFAULT_MAX_DAYS))
    max_pages = args.max_pages or int(data.get("max_pages", DEFAULT_MAX_PAGES))
    if max_messages < 1 or max_days < 1 or max_pages < 1:
        raise ChannelOpsError("max_messages/max_days/max_pages must be >= 1")

    archive_arg = args.archive_dir or data.get("archive_dir")
    archive_dir = Path(archive_arg).expanduser() if archive_arg else _default_archive_dir()
    if not archive_dir.is_absolute():
        archive_dir = Path.cwd() / archive_dir

    since_raw = args.since or data.get("since")
    cutoff = None
    if since_raw:
        cutoff = dt.datetime.combine(_parse_date(str(since_raw)), dt.time(0, 0), tzinfo=KST)

    log_arg = args.log_file or data.get("log_file")
    log_file = Path(log_arg).expanduser() if log_arg else _default_log_file()
    if not log_file.is_absolute():
        log_file = Path.cwd() / log_file

    return Config(
        guild_id=str(guild_id),
        channel_ids=channel_ids,
        archive_dir=archive_dir,
        log_file=log_file,
        base_url=str(args.base_url or data.get("base_url") or API_BASE),
        max_messages=max_messages,
        max_days=max_days,
        max_pages=max_pages,
        apply=bool(args.apply or data.get("apply", False)),
        cutoff=cutoff,
        min_level=args.min_level,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="channel_ops.py",
        description="Discord channel backup, archive rename (no deletes) and new channel creation.",
    )
    parser.add_argument("--version", action="version", version=f"channel_ops {VERSION}")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="allow rename/create/post (default: dry-run)")
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="force dry-run (default); writes local backups only, no channel changes",
    )
    parser.add_argument("--guild-id", help="Discord guild (server) ID")
    parser.add_argument(
        "--channel",
        action="append",
        default=[],
        metavar="ID_OR_NAME",
        help="channel ID or name; repeatable (default: all text channels)",
    )
    parser.add_argument("--config", help="JSON config file (guild_id, channels, limits, archive_dir)")
    parser.add_argument("--since", metavar="YYYY-MM-DD", help="backup cutoff date (default: yesterday KST)")
    parser.add_argument("--max-messages", type=int, help="rotation limit: messages after cutoff (default 200)")
    parser.add_argument("--max-days", type=int, help="rotation limit: channel age in days (default 7)")
    parser.add_argument("--max-pages", type=int, help=f"max backup pages (default {DEFAULT_MAX_PAGES})")
    parser.add_argument("--archive-dir", help="backup directory (default: <repo>/tmp/channel-archive)")
    parser.add_argument("--log-file", help="logfmt log file (default: <repo>/tmp/channel-ops/channel-ops.log)")
    parser.add_argument("--token-file", help="file containing the bot token (env DISCORD_BOT_TOKEN wins if set)")
    parser.add_argument("--env-file", help="KEY=VALUE file loaded before config/token (existing env wins)")
    parser.add_argument("--base-url", help="API base URL (default: Discord; use only for local mocks/tests)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="HTTP timeout seconds")
    parser.add_argument("--max-retries", type=int, default=MAX_RETRIES, help=f"429 retries (default {MAX_RETRIES})")
    parser.add_argument("--min-level", choices=("debug", "info", "warn", "error"), default="info")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.max_retries < 0:
        print("error: --max-retries must be >= 0", file=sys.stderr)
        return 2
    if args.env_file:
        _load_env_file(args.env_file)

    log_file = _default_log_file()
    try:
        cfg = _config_from_args(args)
        log_file = cfg.log_file
        log_file.parent.mkdir(parents=True, exist_ok=True)
        silent_log.configure(
            app="channel-ops",
            module="ops",
            file=str(log_file),
            console=True,
            min_level=cfg.min_level,
        )
        token = _read_token(args.token_file)
        client = DiscordClient(
            token,
            base_url=cfg.base_url,
            timeout=args.timeout,
            max_retries=args.max_retries,
        )
        return run(cfg, client, apply_mode=cfg.apply)
    except ChannelOpsError as exc:
        silent_log.log("error", str(exc))
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        silent_log.log("warn", "interrupted by user")
        return 130


if __name__ == "__main__":
    sys.exit(main())