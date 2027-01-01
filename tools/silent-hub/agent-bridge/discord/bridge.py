"""Discord ↔ agent-bridge 브리지 진입점(facade).

한 프로세스가 토큰 있는 프로필(봇) 전부를 프로필별 스레드로 처리한다.
외부 의존성 없이 Python 3 표준 라이브러리만으로 Discord Gateway
웹소켓(핸드셰이크·프레임·하트비트·재연결·resume)과 REST 전송을 구현한다.

기본 응답 방식은 멘션·답글·DM만이다. 이 경우 MESSAGE_CONTENT 특권
인텐트 없이도 본문이 온다. 채널 전체 응답을 켤 때만 그 인텐트를
요청하며, Developer Portal에서도 켜야 한다.
공식 문서: https://docs.discord.com/developers/events/gateway

기존 단일 bridge.py를 책임별 모듈로 나눴다. 이 파일은 예전처럼
`import bridge` 또는 `python bridge.py`로 쓰는 공개 진입점이며,
나눠진 모듈의 모든 이름을 그대로 재노출한다.

- bridge_config.py     상수·로그·Gateway 인텐트·초대 URL·설정 검증
- bridge_messages.py   메시지 판정, 프롬프트·문맥 구성, 승인 버튼·첨부 추출
- bridge_rest.py       Discord REST 클라이언트(429·5xx 재시도, 첨부 multipart)
- bridge_websocket.py  RFC 6455 웹소켓 클라이언트 최소 구현
- bridge_recovery.py   오프라인 사유 분류·quota 회복 시각 추정·표시
- bridge_presence.py   상태(워터마크)·presence·백엔드 상태·오프라인 쿨다운
- bridge_handlers.py   메시지 처리·맥락 판정·릴레이 호출·워커 루프
- bridge_approvals.py  승인 버튼 상호작용 처리
- bridge_gateway.py    Gateway 연결·resume·catch-up·하트비트
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import queue
import sys
import threading
import time

# 공통 모듈(bridge-client/relay_client.py)을 같은 저장소 안에서 불러온다
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bridge-client"))

from relay_client import (  # noqa: E402
    RelayClient,
    log_line as _client_log_line,  # noqa: F401  기존 bridge 모듈 이름 호환
    parse_prompt,
    profile_token,
    relay_token_from_config,
    split_text,
)

from bridge_approvals import BridgeApprovalMixin  # noqa: E402
from bridge_config import (  # noqa: E402
    APPROVE_MARKER_RE,
    ATTACH_MARKER_RE,
    DEFAULT_API_BASE,
    DEFAULT_PROMPT_CONTEXT_CHARS,
    DENIED_ATTACHMENT_NAMES,
    DENIED_ATTACHMENT_SUFFIXES,
    DENIED_ATTACHMENT_WORDS,
    FATAL_CLOSE_CODES,
    INTENT_DIRECT_MESSAGES,
    INTENT_GUILD_MESSAGES,
    INTENT_GUILDS,
    INTENT_MESSAGE_CONTENT,
    INVITE_PERMISSIONS,
    MESSAGE_LIMIT,
    PERM_ATTACH_FILES,
    PERM_READ_MESSAGE_HISTORY,
    PERM_SEND_MESSAGES,
    PERM_SEND_MESSAGES_IN_THREADS,
    PERM_VIEW_CHANNEL,
    SNOWFLAKE_RE,
    TOOL_NAME,
    USER_AGENT,
    DiscordConfig,
    _id_set,
    gateway_intents,
    invite_url,
    load_config,
    log_line,
    model_available,
    parse_disabled_until,
    set_log_file,
    validate_config,
)
from bridge_gateway import BridgeGatewayMixin  # noqa: E402
from bridge_handlers import BridgeHandlerMixin  # noqa: E402
from bridge_messages import (  # noqa: E402
    approve_components,
    attachment_lines,
    build_prompt,
    extract_approve,
    extract_attachment,
    ext_approve_components,
    format_context,
    is_mentioned,
    is_reply_to_me,
    should_handle,
    strip_my_mentions,
)
from bridge_presence import BridgePresenceMixin  # noqa: E402
from bridge_recovery import (  # noqa: E402
    KST,
    _RESETS_AT_RE,
    _RETRY_AFTER_RE,
    _TRY_AGAIN_RE,
    estimate_quota_reset,
    format_reset_feedback,
    next_reset_from_rule,
    offline_reason_of,
    offline_reply,
    parse_reset_from_error,
)
from bridge_rest import DiscordAPIError, DiscordRestClient  # noqa: E402
from bridge_websocket import (  # noqa: E402
    OP_BINARY,
    OP_CLOSE,
    OP_CONTINUATION,
    OP_PING,
    OP_PONG,
    OP_TEXT,
    _WS_GUID,
    GatewayClosed,
    WebSocketConnection,
    decode_frame_header,
    encode_frame,
)


class DiscordProfileBridge(
    BridgePresenceMixin,
    BridgeHandlerMixin,
    BridgeApprovalMixin,
    BridgeGatewayMixin,
):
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
    parser = argparse.ArgumentParser(description="Discord <-> agent-bridge bridge")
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
            print(invite_url(args.invite_url))  # silent-log-exception: --invite-url prints the URL to stdout for copy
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
