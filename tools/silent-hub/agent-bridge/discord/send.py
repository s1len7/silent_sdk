"""에이전트용 Discord 메시지 전송 CLI.

브리지와 같은 config.json·token_env 로딩을 재사용한다. 멘션은
allowed_bot_ids에 있는 에이전트 프로필만 허용한다(봇 간 루프 방지).
사용법:
  python send.py --profile junie --channel <channel_id> --mention kilo "내용"
"""
# silent-log-exception: CLI stdout output is the interface, not a log record

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bridge-client"))
from relay_client import profile_token  # noqa: E402

CONFIG_PATH = Path(__file__).resolve().parent / "config.json"


def load_config(path=CONFIG_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resolve_mentions(config, names):
    """프로필 이름을 멘션 ID로 바꾼다. allowed_bot_ids 밖이면 거부."""
    allowed = {str(v) for v in config.get("allowed_bot_ids", [])}
    profiles = config.get("profiles", {})
    ids = []
    for name in names:
        app_id = str(profiles.get(name, {}).get("application_id") or "").strip()
        if not app_id:
            raise ValueError(f"mention target has no application_id: {name}")
        if allowed and app_id not in allowed:
            raise ValueError(f"mention target not in allowed_bot_ids: {name}")
        ids.append(app_id)
    return ids


def build_payload(text, mention_ids):
    prefix = "".join(f"<@{i}> " for i in mention_ids)
    return {
        "content": (prefix + text)[:2000],
        "allowed_mentions": {"parse": [], "users": mention_ids},
    }


def send(config, profile, channel, text, mention_names, opener=urllib.request.urlopen):
    profiles = config.get("profiles", {})
    if profile not in profiles:
        raise ValueError(f"unknown profile: {profile}")
    token = profile_token(profiles[profile], default_env=f"DISCORD_{profile.upper()}_TOKEN")
    if not token:
        raise RuntimeError(f"token not found for profile: {profile}")
    payload = build_payload(text, resolve_mentions(config, mention_names))
    base = str(config.get("discord_api_base") or "https://discord.com/api/v10").rstrip("/")
    request = urllib.request.Request(
        f"{base}/channels/{channel}/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
            "User-Agent": "DiscordBot (https://github.com/s1len7/silent_sdk, 0.1.0)",
        },
        method="POST",
    )
    with opener(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Discord 메시지 전송 (에이전트용)")
    parser.add_argument("--profile", required=True)
    parser.add_argument("--channel", required=True)
    parser.add_argument("--mention", action="append", default=[])
    parser.add_argument("text")
    args = parser.parse_args(argv)
    result = send(load_config(), args.profile, args.channel, args.text, args.mention)
    print(result.get("id", ""))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        print(f"[fatal] {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
