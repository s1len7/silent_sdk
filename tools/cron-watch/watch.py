#!/usr/bin/env python3
"""Edge-triggered Ubuntu cron monitor for HTTP uptime, disk, memory, and SSL expiry."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import socket
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

# Optional silent-log integration (graceful fallback when run standalone)
_REPO_ROOT = Path(__file__).resolve().parents[2]
_SILENT_LOG_DIR = _REPO_ROOT / "tools" / "silent-log"
if _SILENT_LOG_DIR.is_dir():
    sys.path.insert(0, str(_SILENT_LOG_DIR))
try:
    import silent_log  # type: ignore

    silent_log.configure(module="cron-watch", file="")

    def log_info(msg: str) -> None:
        silent_log.log("info", msg)
except Exception:  # pragma: no cover - fallback when standalone
    def log_info(msg: str) -> None:
        print(f"[cron-watch] {msg}", file=sys.stderr)


def load_state(state_path: Path) -> dict[str, dict[str, Any]]:
    if not state_path.exists():
        return {}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state_path: Path, state: dict[str, dict[str, Any]]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, state_path)


def check_http(item: dict[str, Any], timeout: int = 10) -> tuple[bool, str]:
    url = item["url"]
    expected = item.get("expected_status", [200])
    req = urllib.request.Request(url, headers={"User-Agent": "silent-cron-watch/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = resp.getcode()
            ok = code in expected
            return ok, f"HTTP {code}"
    except urllib.error.HTTPError as exc:
        ok = exc.code in expected
        return ok, f"HTTP {exc.code}"
    except Exception as exc:
        return False, f"ERR {type(exc).__name__}: {exc}"


def check_disk(item: dict[str, Any]) -> tuple[bool, str]:
    path = item.get("path", "/")
    max_pct = float(item.get("max_percent", 85))
    usage = shutil.disk_usage(path)
    pct = (usage.used / usage.total) * 100.0 if usage.total else 0.0
    ok = pct < max_pct
    return ok, f"{pct:.1f}% used (limit {max_pct:.0f}%)"


def parse_meminfo(text: str) -> float:
    total_kb = 0
    avail_kb = 0
    for line in text.splitlines():
        if line.startswith("MemTotal:"):
            total_kb = int(line.split()[1])
        elif line.startswith("MemAvailable:"):
            avail_kb = int(line.split()[1])
    if total_kb <= 0:
        raise ValueError("MemTotal missing")
    return ((total_kb - avail_kb) / total_kb) * 100.0


def check_memory(item: dict[str, Any], meminfo_path: Path = Path("/proc/meminfo")) -> tuple[bool, str]:
    max_pct = float(item.get("max_percent", 90))
    if not meminfo_path.exists():
        return True, "skip (/proc/meminfo unavailable)"
    pct = parse_meminfo(meminfo_path.read_text(encoding="utf-8"))
    ok = pct < max_pct
    return ok, f"{pct:.1f}% used (limit {max_pct:.0f}%)"


def days_until_ssl_expiry(host: str, port: int = 443, timeout: int = 10, now: dt.datetime | None = None) -> float:
    ctx = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as ssock:
            cert = ssock.getpeercert()
    not_after = cert.get("notAfter")
    if not not_after:
        raise ValueError("missing notAfter in certificate")
    expires_at = dt.datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=dt.timezone.utc)
    ref = now or dt.datetime.now(dt.timezone.utc)
    return (expires_at - ref).total_seconds() / 86400.0


def check_ssl(item: dict[str, Any], timeout: int = 10) -> tuple[bool, str]:
    host = item["host"]
    port = int(item.get("port", 443))
    min_days = float(item.get("min_days", 14))
    try:
        days = days_until_ssl_expiry(host, port=port, timeout=timeout)
        ok = days >= min_days
        return ok, f"{days:.1f} days left (limit {min_days:.0f}d)"
    except Exception as exc:
        return False, f"ERR {type(exc).__name__}: {exc}"


def evaluate_checks(
    config: dict[str, Any],
    prev_state: dict[str, dict[str, Any]],
    *,
    runners: dict[str, Any] | None = None,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    fn_map = runners or {
        "http": check_http,
        "disk": check_disk,
        "memory": check_memory,
        "ssl": check_ssl,
    }
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    next_state: dict[str, dict[str, Any]] = {}
    events: list[dict[str, Any]] = []

    sections = [
        ("http", config.get("http_checks", [])),
        ("disk", config.get("disk_checks", [])),
        ("memory", config.get("memory_checks", [])),
        ("ssl", config.get("ssl_checks", [])),
    ]
    for kind, items in sections:
        runner = fn_map[kind]
        for item in items:
            name = item["name"]
            key = f"{kind}:{name}"
            ok, detail = runner(item)
            status = "ok" if ok else "alert"
            prev = prev_state.get(key)
            prev_status = prev.get("status") if isinstance(prev, dict) else None
            next_state[key] = {
                "kind": kind,
                "name": name,
                "status": status,
                "detail": detail,
                "updated_at": now_iso,
            }
            # Edge-triggered: alert on transition into alert, or recovery from alert -> ok
            if (prev_status is None and status == "alert") or (
                prev_status is not None and prev_status != status
            ):
                events.append(
                    {
                        "key": key,
                        "kind": kind,
                        "name": name,
                        "from": prev_status or "unknown",
                        "to": status,
                        "detail": detail,
                    }
                )
    return next_state, events


def format_discord_message(host_label: str, events: list[dict[str, Any]]) -> str:
    lines = [f"[cron-watch:{host_label}] 상태 변화 {len(events)}건"]
    for ev in events:
        badge = "RECOVERY" if ev["to"] == "ok" else "ALERT"
        lines.append(f"- [{badge}] {ev['kind']}:{ev['name']} ({ev['from']} -> {ev['to']}) — {ev['detail']}")
    return "\n".join(lines)


def send_discord_message(channel_id: str, token: str, content: str, mention_user_id: str = "") -> None:
    allowed_users: list[str] = []
    if mention_user_id:
        content = f"<@{mention_user_id}> {content}"
        allowed_users.append(mention_user_id)
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages",
        data=json.dumps(
            {
                "content": content[:1990],
                "allowed_mentions": {"users": allowed_users},
            }
        ).encode("utf-8"),
        headers={
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
            "User-Agent": "DiscordBot (https://github.com/s1len7/silent_sdk, 1.0)",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Edge-triggered cron monitor")
    parser.add_argument("--config", default=str(Path(__file__).with_name("config.json")))
    parser.add_argument("--state", default="")
    parser.add_argument("--dry-run", action="store_true", help="Do not send Discord messages")
    args = parser.parse_args(argv)

    cfg_path = Path(args.config)
    config = json.loads(cfg_path.read_text(encoding="utf-8"))
    state_path = Path(args.state or config.get("state_file") or Path(__file__).with_name("state.json"))
    host_label = config.get("host_label") or socket.gethostname()

    prev = load_state(state_path)
    nxt, events = evaluate_checks(config, prev)
    save_state(state_path, nxt)

    if not events:
        log_info(f"quiet ({len(nxt)} checks)")
        return 0

    msg = format_discord_message(host_label, events)
    print(msg)

    notify = config.get("discord", {})
    if args.dry_run or not notify.get("enabled"):
        return 0

    token_env = notify.get("token_env", "DISCORD_WATCH_TOKEN")
    token = os.environ.get(token_env, "")
    channel_id = str(notify.get("channel_id", ""))
    mention_user_id = str(notify.get("mention_user_id", ""))
    if token and channel_id:
        send_discord_message(channel_id, token, msg, mention_user_id=mention_user_id)
        log_info(f"sent {len(events)} event(s) to discord channel {channel_id}")
    else:
        log_info(f"discord notify skipped (missing {token_env} or channel_id)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
