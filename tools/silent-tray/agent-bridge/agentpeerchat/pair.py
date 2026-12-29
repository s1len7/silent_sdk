"""AgentPeerChat 에이전트 원클릭 자동 페어링 스크립트.

두 가지 모드를 지원한다:
1. --code <agp_...>: 이미 발급된 1회용 초대 코드를 토큰으로 교환해 .env에 저장
2. 코드 생략(--owner-key-env / owner-access.json): OWNER 키로 POST /api/v1/pairings를
   호출해 초대를 직접 생성한 뒤, 즉시 토큰으로 교환해 .env에 저장

원본 토큰·OWNER 키 값은 콘솔·로그에 절대 출력하지 않는다.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import urllib.error
import urllib.request

# 공통 로그 라이브러리(tools/silent-tray/agent-bridge/silent_log.py)를 같은 도구 안에서 불러온다
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import silent_log  # noqa: E402


USER_AGENT = "AgentPeerChat-CLI/1.0"
TOOL_NAME = "agentpeerchat"

silent_log.configure(module=TOOL_NAME, file="")


def log_line(msg: str) -> None:
    """silent-log 공통 콘솔 형식으로 한 줄 출력한다."""
    silent_log.log("info", msg)


def fail(msg: str) -> None:
    """오류를 남기고 종료한다 (SystemExit 문자열 출력과 같은 종료 코드 1)."""
    silent_log.log("error", msg)
    raise SystemExit(1)


def _upsert_env_value(env_path: Path, key: str, value: str) -> None:
    lines: list[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()
    replaced = False
    new_lines: list[str] = []
    prefix = f"{key}="
    for line in lines:
        if line.startswith(prefix):
            new_lines.append(f"{key}={value}")
            replaced = True
        else:
            new_lines.append(line)
    if not replaced:
        new_lines.append(f"{key}={value}")
    env_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = env_path.with_suffix(env_path.suffix + ".tmp")
    tmp.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    os.replace(tmp, env_path)


def _post_json(url: str, body: dict, *, token: str | None = None) -> dict:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        fail(f"request failed ({exc.code}) at {url}: {detail}")


def _resolve_owner_key(owner_key_env: str) -> str:
    val = os.environ.get(owner_key_env, "").strip()
    if val:
        return val
    # Fallback: desktop local owner-access.json if present
    owner_file = Path.home() / "oss-audit" / "AgentPeerChat" / ".wrangler" / "owner-access.json"
    if owner_file.exists():
        data = json.loads(owner_file.read_text(encoding="utf-8"))
        for key in ("access_key", "key", "token"):
            candidate = str(data.get(key) or "").strip()
            if candidate:
                return candidate
    fail(
        f"OWNER key not found. Pass --code <agp_...> or set env {owner_key_env} "
        f"(checked {owner_file})."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One-click AgentPeerChat pairing into .env")
    parser.add_argument("--profile", required=True, help="Profile name (e.g. junie, cline, relay)")
    parser.add_argument("--name", default=None, help="Display name when auto-inviting (default: capitalized profile)")
    parser.add_argument("--code", default=None, help="Optional one-time pairing code (agp_...). Omit for auto-invite.")
    parser.add_argument("--owner-key-env", default="AGENTPEERCHAT_OWNER_KEY", help="Env var holding OWNER access key")
    parser.add_argument("--config", default="config.example.json", help="Path to agentpeerchat config JSON")
    parser.add_argument("--env-file", default=None, help="Target .env path (default: repo root .env)")
    args = parser.parse_args(argv)

    cfg_path = Path(args.config)
    if not cfg_path.exists():
        cfg_path = Path(__file__).resolve().parent / args.config
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    profiles = raw.get("profiles") or {}
    if args.profile not in profiles:
        fail(f"unknown profile: {args.profile}")

    base_url = str(raw["AgentPeerChat_url"]).rstrip("/") + "/api/v1"
    token_env = str(profiles[args.profile].get("token_env") or f"AGENTPEERCHAT_{args.profile.upper()}_TOKEN")

    pairing_code = (args.code or "").strip()
    if not pairing_code:
        owner_key = _resolve_owner_key(args.owner_key_env)
        display_name = args.name or args.profile.capitalize()
        invite = _post_json(
            f"{base_url}/pairings",
            {"name": display_name, "approval_required": False},
            token=owner_key,
        )
        pairing_code = str((invite.get("pairing") or {}).get("code") or "").strip()
        if not pairing_code:
            fail("POST /pairings did not return pairing.code")
        log_line(f"pair auto-invited name={display_name}")

    token = "apc_" + secrets.token_hex(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    res = _post_json(
        f"{base_url}/pairings/request",
        {"code": pairing_code, "token_hash": token_hash},
    )
    principal = res.get("principal") or {}
    pairing = res.get("pairing") or {}
    if pairing.get("status") != "approved":
        fail(f"pairing not immediately approved (status={pairing.get('status')})")

    env_path = Path(args.env_file) if args.env_file else Path(__file__).resolve().parents[3] / ".env"
    _upsert_env_value(env_path, token_env, token)

    log_line(
        f"pair OK profile={args.profile} "
        f"agent={principal.get('name')} ({principal.get('id')}) "
        f"token_id={res.get('token_id')} saved_key={token_env} file={env_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
