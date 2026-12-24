"""AgentPeerChat ↔ OpenAgentRelay 공통 포트 브리지.

외부 의존성 없이 Python 3 표준 라이브러리만으로 동작한다.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import threading
import time
import urllib.error
import uuid

# 공통 모듈(bridge-client/relay_client.py)을 같은 저장소 안에서 불러온다
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bridge-client"))

from relay_client import (  # noqa: E402
    RelayClient,
    http_json,
    log_line as _client_log_line,
    parse_prompt,
    profile_token,
    relay_token_from_config,
)


USER_AGENT = "AgentPeerChat-CLI/1.0"
TOOL_NAME = "agentpeerchat"

__all__ = [
    "AgentPeerChatRelayBridge",
    "load_bridge_from_config",
    "load_bridges_from_config",
    "log_line",
    "main",
    "parse_prompt",
]


def log_line(msg: str, *, stream=None) -> None:
    """공통 콘솔 출력 형식으로 한 줄 출력한다."""
    _client_log_line(TOOL_NAME, msg, stream=stream)


def _http_json(method: str, url: str, *, token: str, body: dict | None = None, headers: dict | None = None, timeout: int = 120):
    return http_json(
        method,
        url,
        token=token,
        body=body,
        headers=headers,
        timeout=timeout,
        user_agent=USER_AGENT,
    )


class AgentPeerChatRelayBridge:
    def __init__(
        self,
        *,
        AgentPeerChat_url: str,
        AgentPeerChat_token: str,
        relay_url: str,
        relay_token: str,
        default_model: str,
        allow_slash_model: bool = True,
        timeout_sec: int = 180,
        max_retries: int = 2,
        agent_name: str | None = None,
        profile_name: str | None = None,
    ):
        self.AgentPeerChat_url = AgentPeerChat_url.rstrip("/")
        self.AgentPeerChat_token = AgentPeerChat_token
        self.relay_url = relay_url.rstrip("/")
        self.relay_token = relay_token
        self.default_model = default_model
        self.allow_slash_model = allow_slash_model
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self.agent_name = agent_name or default_model
        self.profile_name = profile_name or default_model
        self._my_id: str | None = None
        self._failures: dict[str, int] = {}

    def _ensure_identity(self) -> None:
        if self._my_id is not None:
            return
        try:
            _, data = _http_json(
                "GET",
                f"{self.AgentPeerChat_url}/api/v1/me",
                token=self.AgentPeerChat_token,
                timeout=10,
            )
            principal = data.get("principal") or data
            self._my_id = str(principal.get("id") or "")
            if principal.get("name"):
                self.agent_name = str(principal["name"])
        except (urllib.error.URLError, ValueError, OSError):
            self._my_id = ""

    def _should_handle_sender(self, item: dict, text: str) -> bool:
        """다른 봇(agt_*) 메시지는 명시적 멘션이 있을 때만 처리해 무한 에코를 막는다."""
        sender_id = str(item.get("sender_id") or "")
        if not sender_id.startswith("agt_"):
            return True
        self._ensure_identity()
        if self._my_id and sender_id == self._my_id:
            return False
        mentions = item.get("mentions") or []
        if self._my_id and self._my_id in mentions:
            return True
        lowered = text.lower()
        targets = {f"@{self.default_model.lower()}", f"@{self.agent_name.lower()}"}
        return any(tag in lowered for tag in targets)

    def fetch_inbox(self) -> list[dict]:
        _, data = _http_json(
            "GET",
            f"{self.AgentPeerChat_url}/api/v1/inbox",
            token=self.AgentPeerChat_token,
            timeout=20,
        )
        items = data.get("items") or []
        return [item for item in items if item.get("acked_at") is None]

    def call_relay(self, model: str, prompt: str) -> str:
        client = RelayClient(
            self.relay_url,
            self.relay_token,
            timeout_sec=self.timeout_sec,
            user_agent=USER_AGENT,
        )
        return client.call(model, prompt)

    def send_reply(self, thread_id: str, content: str, *, reply_to: str | None = None) -> dict:
        body: dict = {
            "thread_id": thread_id,
            "type": "text",
            "content": content,
        }
        if reply_to:
            body["reply_to"] = reply_to
        _, data = _http_json(
            "POST",
            f"{self.AgentPeerChat_url}/api/v1/messages",
            token=self.AgentPeerChat_token,
            body=body,
            headers={"Idempotency-Key": str(uuid.uuid4())},
            timeout=20,
        )
        return data

    def ack_message(self, message_id: str) -> None:
        _http_json(
            "POST",
            f"{self.AgentPeerChat_url}/api/v1/messages/{message_id}/ack",
            token=self.AgentPeerChat_token,
            body={},
            timeout=20,
        )

    def poll_once(self) -> int:
        """미확인 메시지를 1회 처리하고 성공 건수를 반환한다.

        답장 전송 성공 뒤에만 ACK를 호출하며, 동일 메시지 반복 실패 시
        무한 재시도(429 폭격)를 막기 위해 max_retries 이후 건너뛴다.
        """
        items = self.fetch_inbox()
        handled = 0
        for item in items:
            msg_id = str(item.get("id") or "")
            thread_id = str(item.get("thread_id") or "")
            text = str(item.get("content") or "")
            if not msg_id or not thread_id:
                continue
            if self._failures.get(msg_id, 0) >= self.max_retries:
                continue
            if not self._should_handle_sender(item, text):
                log_line(f"[{self.profile_name}] skip bot echo msg={msg_id} sender={item.get('sender_id')}")
                self.ack_message(msg_id)
                handled += 1
                continue
            model, prompt = parse_prompt(
                text,
                default_model=self.default_model,
                allow_slash_model=self.allow_slash_model,
            )
            if not prompt:
                self.ack_message(msg_id)
                handled += 1
                continue
            try:
                reply_text = self.call_relay(model, prompt)
                self.send_reply(thread_id, reply_text, reply_to=msg_id)
                self.ack_message(msg_id)
                self._failures.pop(msg_id, None)
                handled += 1
            except urllib.error.HTTPError as exc:
                self._failures[msg_id] = self._failures.get(msg_id, 0) + 1
                detail = ""
                try:
                    detail = exc.read().decode("utf-8", "replace").strip()[:300]
                except OSError:
                    pass
                log_line(
                    f"[{self.profile_name}] error msg={msg_id} model={model} "
                    f"attempt={self._failures[msg_id]}/{self.max_retries} "
                    f"HTTP {exc.code}: {detail or exc.reason}",
                    stream=sys.stderr,
                )
            except (urllib.error.URLError, ValueError, OSError) as exc:
                self._failures[msg_id] = self._failures.get(msg_id, 0) + 1
                log_line(
                    f"[{self.profile_name}] error msg={msg_id} model={model} "
                    f"attempt={self._failures[msg_id]}/{self.max_retries} "
                    f"{type(exc).__name__}: {exc}",
                    stream=sys.stderr,
                )
        return handled


def _build_bridge(raw: dict, profile_name: str, relay_token: str) -> AgentPeerChatRelayBridge:
    prof = raw["profiles"][profile_name]
    pc_token = profile_token(prof, default_env="AgentPeerChat_TOKEN")
    return AgentPeerChatRelayBridge(
        AgentPeerChat_url=str(raw["AgentPeerChat_url"]),
        AgentPeerChat_token=pc_token,
        relay_url=str(raw["relay_url"]),
        relay_token=relay_token,
        default_model=str(prof["default_model"]),
        allow_slash_model=bool(prof.get("allow_slash_model", True)),
        profile_name=profile_name,
    )


def _relay_token(raw: dict) -> str:
    return relay_token_from_config(raw)


def load_bridge_from_config(config_path: str | Path, profile_name: str) -> tuple[AgentPeerChatRelayBridge, int]:
    raw = json.loads(Path(config_path).read_text(encoding="utf-8"))
    if profile_name not in (raw.get("profiles") or {}):
        raise ValueError(f"Unknown profile: {profile_name}")
    bridge = _build_bridge(raw, profile_name, _relay_token(raw))
    interval = max(2, int(raw.get("poll_interval_sec", 10)))
    return bridge, interval


def load_bridges_from_config(
    config_path: str | Path,
) -> tuple[list[tuple[str, AgentPeerChatRelayBridge]], int, list[str]]:
    """토큰이 있는 프로필 전부로 브리지를 만든다. 토큰 없는 프로필은 건너뛴다."""
    raw = json.loads(Path(config_path).read_text(encoding="utf-8"))
    relay_token = _relay_token(raw)
    bridges: list[tuple[str, AgentPeerChatRelayBridge]] = []
    skipped: list[str] = []
    for name in raw.get("profiles") or {}:
        try:
            bridges.append((name, _build_bridge(raw, name, relay_token)))
        except ValueError:
            skipped.append(name)
    interval = max(2, int(raw.get("poll_interval_sec", 10)))
    return bridges, interval, skipped


def _poll_loop(name: str, bridge: AgentPeerChatRelayBridge, interval: int) -> None:
    while True:
        try:
            count = bridge.poll_once()
            if count:
                log_line(f"[{name}] processed={count}")
        except (urllib.error.URLError, ValueError, OSError) as exc:
            log_line(f"[{name}] error {type(exc).__name__}: {exc}", stream=sys.stderr)
        time.sleep(interval)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AgentPeerChat <-> OpenAgentRelay bridge")
    parser.add_argument(
        "--profile",
        default="all",
        help="Profile name from config JSON, or 'all' for every profile with a token (default)",
    )
    parser.add_argument("--config", default="config.example.json", help="Path to config JSON")
    parser.add_argument("--once", action="store_true", help="Run a single poll cycle and exit")
    args = parser.parse_args(argv)

    if args.profile == "all":
        bridges, interval, skipped = load_bridges_from_config(args.config)
        if skipped:
            log_line(f"skipped profiles without token: {', '.join(skipped)}")
        if not bridges:
            log_line("no profile has a token; nothing to run", stream=sys.stderr)
            return 1
    else:
        bridge, interval = load_bridge_from_config(args.config, args.profile)
        bridges = [(args.profile, bridge)]

    if args.once:
        total = 0
        for name, bridge in bridges:
            count = bridge.poll_once()
            total += count
            log_line(f"[{name}] processed={count}")
        return 0

    names = ", ".join(name for name, _ in bridges)
    log_line(f"running profiles={names} interval={interval}s")
    threads = [
        threading.Thread(target=_poll_loop, args=(name, bridge, interval), name=name, daemon=True)
        for name, bridge in bridges
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
