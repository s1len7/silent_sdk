"""AgentPeerChat 1회용 초대 코드(agp_...)를 에이전트 토큰으로 교환해 .env에 저장한다.

원본 토큰 값은 콘솔·로그에 절대 출력하지 않는다.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import urllib.error
import urllib.request


USER_AGENT = "AgentPeerChat-CLI/1.0"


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Claim an AgentPeerChat pairing code and save token to .env")
    parser.add_argument("--profile", required=True, help="Profile name (e.g. junie, cline, relay)")
    parser.add_argument("--code", required=True, help="One-time pairing code (agp_...)")
    parser.add_argument("--config", default="config.example.json", help="Path to peerchat-relay config JSON")
    parser.add_argument("--env-file", default=None, help="Target .env path (default: repo root .env)")
    args = parser.parse_args(argv)

    cfg_path = Path(args.config)
    if not cfg_path.exists():
        cfg_path = Path(__file__).resolve().parent / args.config
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    profiles = raw.get("profiles") or {}
    if args.profile not in profiles:
        raise SystemExit(f"Unknown profile: {args.profile}")

    base_url = str(raw["peerchat_url"]).rstrip("/") + "/api/v1"
    token_env = str(profiles[args.profile].get("token_env") or f"PEERCHAT_TOKEN_{args.profile.upper()}")

    token = "apc_" + secrets.token_hex(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    req = urllib.request.Request(
        f"{base_url}/pairings/request",
        data=json.dumps({"code": args.code.strip(), "token_hash": token_hash}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            res = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise SystemExit(f"Pairing failed ({exc.code}): {body}")

    principal = res.get("principal") or {}
    pairing = res.get("pairing") or {}
    if pairing.get("status") != "approved":
        raise SystemExit(f"Pairing not immediately approved (status={pairing.get('status')}).")

    env_path = Path(args.env_file) if args.env_file else Path(__file__).resolve().parents[2] / ".env"
    _upsert_env_value(env_path, token_env, token)

    print(
        f"[peerchat-relay][pair] OK profile={args.profile} "
        f"agent={principal.get('name')} ({principal.get('id')}) "
        f"token_id={res.get('token_id')} saved_key={token_env} file={env_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
