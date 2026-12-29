"""채팅방 포트(agentpeerchat, discord 등)가 함께 쓰는 공통 모듈.

로그 형식, 프롬프트 파싱, OpenAgentRelay 호출, 긴 텍스트 나누기를
한곳에 둔다. 외부 의존성 없이 Python 3 표준 라이브러리만으로 동작한다.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request

# 공통 로그 라이브러리(tools/silent-tray/agent-bridge/silent_log.py)를 같은 도구 안에서 불러온다
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import silent_log  # noqa: E402


SLASH_MODEL_RE = re.compile(r"^/([A-Za-z0-9._-]+)\s+(.+)$", re.DOTALL)


def log_line(tool_name: str, msg: str, *, stream=None) -> None:
    """silent-log 공통 콘솔 형식으로 한 줄 출력한다. stderr로 요청하면 error 수준으로 남긴다."""
    silent_log.configure(module=tool_name)
    silent_log.log("error" if stream is sys.stderr else "info", msg)


def parse_prompt(text: str, *, default_model: str, allow_slash_model: bool) -> tuple[str, str]:
    """메시지 본문에서 (model, prompt)를 추출한다."""
    stripped = (text or "").strip()
    if allow_slash_model:
        match = SLASH_MODEL_RE.match(stripped)
        if match:
            return match.group(1), match.group(2).strip()
    return default_model, stripped


def split_text(text: str, limit: int = 2000) -> list[str]:
    """긴 텍스트를 limit자 이하 조각으로 나눈다.

    줄바꿈, 공백 순으로 끊을 자리를 찾고, 없으면 limit에서 그대로 자른다.
    빈 텍스트는 빈 목록을 반환한다.
    """
    if limit <= 0:
        raise ValueError("limit must be positive")
    # 코드 펜스를 닫고 다시 여는 여유와 길이 계산 방식 차이를 감안해 조금 짧게 자른다
    effective = limit - 8 if limit > 32 else limit
    remaining = text or ""
    chunks: list[str] = []
    while len(remaining) > effective:
        window = remaining[:effective]
        cut = window.rfind("\n")
        if cut < effective // 2:
            cut = window.rfind(" ")
        if cut < effective // 2:
            cut = effective
            chunks.append(remaining[:cut])
            remaining = remaining[cut:]
        else:
            chunks.append(remaining[:cut].rstrip())
            remaining = remaining[cut:].lstrip("\n ")
    if remaining.strip():
        chunks.append(remaining)
    chunks = [chunk for chunk in chunks if chunk.strip()]
    # 코드 블록 중간에서 잘렸으면 조각마다 펜스를 닫고 다시 연다
    in_fence = False
    for index, chunk in enumerate(chunks):
        if in_fence:
            chunk = "```\n" + chunk
        if chunk.count("```") % 2 == 1:
            chunk = chunk + "\n```"
            in_fence = True
        else:
            in_fence = False
        chunks[index] = chunk
    return chunks


def http_json(
    method: str,
    url: str,
    *,
    token: str,
    body: dict | None = None,
    headers: dict | None = None,
    timeout: int = 120,
    user_agent: str = "silent_sdk-relay-client/1.0",
    auth_scheme: str = "Bearer",
):
    """JSON HTTP 요청을 보내고 (status, data)를 반환한다.

    HTTP 오류는 urllib.error.HTTPError로 그대로 올린다. 호출자가
    상태 코드별 재시도 정책을 정한다.
    """
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req_headers = {
        "Authorization": f"{auth_scheme} {token}",
        "Accept": "application/json",
        "User-Agent": user_agent,
    }
    if data is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        # 본문의 오류 코드(quota_exceeded 등)가 str(exc)에 실려야
        # 호출자가 사유를 분류할 수 있다. 타입·코드는 그대로 둔다.
        try:
            detail = exc.read().decode("utf-8", "replace").strip()[:300]
        except OSError:
            detail = ""
        if detail:
            exc.msg = f"{exc.msg} {detail}"
        raise


class RelayClient:
    """OpenAgentRelay의 OpenAI 호환 /v1/chat/completions 호출기."""

    def __init__(
        self,
        relay_url: str,
        relay_token: str,
        *,
        timeout_sec: int = 180,
        user_agent: str = "silent_sdk-relay-client/1.0",
    ):
        self.relay_url = relay_url.rstrip("/")
        self.relay_token = relay_token
        self.timeout_sec = timeout_sec
        self.user_agent = user_agent

    def call(self, model: str, prompt: str) -> str:
        _, data = http_json(
            "POST",
            f"{self.relay_url}/v1/chat/completions",
            token=self.relay_token,
            body={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
            },
            timeout=self.timeout_sec,
            user_agent=self.user_agent,
        )
        choices = data.get("choices") or []
        if not choices:
            raise ValueError("OpenAgentRelay returned empty choices.")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("OpenAgentRelay returned empty content.")
        return content


def relay_token_from_config(raw: dict) -> str:
    """설정의 relay_token_env가 가리키는 환경변수에서 Relay 토큰을 읽는다."""
    relay_token_env = str(raw.get("relay_token_env") or "RELAY_TOKEN")
    relay_token = os.environ.get(relay_token_env, "").strip()
    if not relay_token:
        raise ValueError(f"Missing env var: {relay_token_env}")
    return relay_token


def profile_token(profile_cfg: dict, *, default_env: str) -> str:
    """프로필 설정의 token_env가 가리키는 환경변수에서 토큰을 읽는다."""
    token_env = str(profile_cfg.get("token_env") or default_env)
    token = os.environ.get(token_env, "").strip()
    if not token:
        raise ValueError(f"Missing env var: {token_env}")
    return token
