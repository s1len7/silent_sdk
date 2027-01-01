"""Discord 브리지 공통 상수·로그·Gateway 인텐트·설정 검증.

기존 discord/bridge.py에서 분리한 모듈이다. 공개 진입점은 bridge.py이며
외부 호출자와 테스트는 계속 bridge.py만 import한다.
"""

from __future__ import annotations

import json
import math
import re
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

# 공통 모듈(bridge-client/relay_client.py)을 같은 저장소 안에서 불러온다
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bridge-client"))

from relay_client import log_line as _client_log_line  # noqa: E402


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
        except OSError:  # 파일 기록 실패는 콘솔 출력을 막지 않는다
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
