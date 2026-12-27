#!/usr/bin/env python3
"""Unified Telegram bot utility (stdlib only): send-only everywhere, polling in one place.

Run modes:
  python3 telegram_bridge.py                      poll Telegram (getUpdates) and reply via handler
  python3 telegram_bridge.py --send "hello"       send one message and exit
  python3 telegram_bridge.py --send "hello" --env-file /path/to/.env --chat-id 123456

Credential resolution order (exact item/key names):
  1. Bitwarden CLI (`bw`), when installed and `BW_SESSION` is unlocked
  2. `.env` file (`--env-file`, `TELEGRAM_ENV_FILE`, or `./.env`)
  3. Process environment variables (`os.environ`) as final fallback

Unified keys:
  TELEGRAM_BOT_TOKEN        bot token (required)
  TELEGRAM_CHAT_ID          default destination chat id for --send
  TELEGRAM_ALLOW_CHAT_IDS   comma-separated allowed chat ids for polling
  TELEGRAM_HANDLER_CMD      command executed per incoming message (text on stdin, reply on stdout)
  TELEGRAM_LOG              jsonl log path for received messages (default: ./messages.jsonl)

Important:
  Only ONE instance should run polling mode (`getUpdates`) per bot token to avoid HTTP 409 conflicts.
  Multiple hosts may safely run `--send` (sendMessage) concurrently with the same token.
"""
import argparse
import json
import os
import pathlib
import shlex
import shutil
import subprocess
import sys
import time
import urllib.request

UNIFIED_KEYS = (
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_CHAT_ID",
    "TELEGRAM_ALLOW_CHAT_IDS",
    "TELEGRAM_HANDLER_CMD",
    "TELEGRAM_LOG",
)


def parse_env_file(path):
    """Parse a simple KEY=VALUE .env file without external dependencies."""
    values = {}
    if not path:
        return values
    env_path = pathlib.Path(path)
    if not env_path.is_file():
        return values
    for raw in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def _bw_get_value(item_name, session=None, bw_cmd=None, timeout=15):
    """Read a secret value from Bitwarden CLI by exact item name.

    Returns the value string (login.password first, then notes), or empty string if unavailable.
    """
    bw = bw_cmd or shutil.which("bw")
    sess = session if session is not None else os.environ.get("BW_SESSION", "")
    if not bw or not sess:
        return ""
    env = dict(os.environ)
    env["BW_SESSION"] = sess
    try:
        proc = subprocess.run(
            [bw, "get", "item", item_name],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if proc.returncode != 0 or not proc.stdout.strip():
        return ""
    try:
        item = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return ""
    login = item.get("login") or {}
    if isinstance(login, dict) and login.get("password"):
        return str(login["password"]).strip()
    if item.get("notes"):
        return str(item["notes"]).strip()
    return ""


def _bw_available(bw_cmd=None, session=None):
    bw = bw_cmd or shutil.which("bw")
    sess = session if session is not None else os.environ.get("BW_SESSION", "")
    return bool(bw and sess)


def load_config(env_file=None, bw_cmd=None, bw_session=None):
    """Resolve unified Telegram configuration.

    Order per key:
      1. Bitwarden (`bw get item <KEY>`) when `bw` and `BW_SESSION` are available
      2. `.env` file (`env_file`, `TELEGRAM_ENV_FILE`, or `./.env`)
      3. Process environment (`os.environ`)
    """
    chosen_env = env_file or os.environ.get("TELEGRAM_ENV_FILE") or ".env"
    file_values = parse_env_file(chosen_env)
    use_bw = _bw_available(bw_cmd=bw_cmd, session=bw_session)

    resolved = {}
    for key in UNIFIED_KEYS:
        val = ""
        if use_bw:
            val = _bw_get_value(key, session=bw_session, bw_cmd=bw_cmd)
        if not val:
            val = file_values.get(key, "")
        if not val:
            val = os.environ.get(key, "")
        resolved[key] = val.strip()

    allow_raw = resolved.get("TELEGRAM_ALLOW_CHAT_IDS", "")
    allow = [c.strip() for c in allow_raw.split(",") if c.strip()]
    chat_id = resolved.get("TELEGRAM_CHAT_ID", "") or (allow[0] if allow else "")
    return {
        "token": resolved.get("TELEGRAM_BOT_TOKEN", ""),
        "chat_id": chat_id,
        "allow": allow,
        "handler": resolved.get("TELEGRAM_HANDLER_CMD", ""),
        "log": resolved.get("TELEGRAM_LOG", "") or "messages.jsonl",
        "env_file": str(chosen_env),
    }


def call(token, method, payload, timeout=40):
    api = f"https://api.telegram.org/bot{token}"
    req = urllib.request.Request(
        f"{api}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def send_message(text, chat_id=None, token=None, env_file=None, timeout=30):
    """Send a Telegram message (truncated to 4096 chars). Returns True on success."""
    if not token or not chat_id:
        cfg = load_config(env_file=env_file)
        token = token or cfg["token"]
        chat_id = chat_id or cfg["chat_id"]
    if not token or not chat_id:
        return False
    body = text if len(text) <= 4096 else text[:4093] + "..."
    result = call(token, "sendMessage", {"chat_id": str(chat_id), "text": body}, timeout=timeout)
    return bool(result.get("ok"))


def handle(handler_cmd, text):
    """Run handler command with incoming text on stdin; return stdout/stderr or None."""
    if not handler_cmd:
        return None
    result = subprocess.run(
        shlex.split(handler_cmd),
        input=text,
        capture_output=True,
        text=True,
        timeout=300,
    )
    return (result.stdout or result.stderr).strip() or None


def poll(cfg):
    token = cfg["token"]
    allow = cfg["allow"]
    handler_cmd = cfg["handler"]
    log_path = cfg["log"]
    offset = 0
    print('level=info msg="telegram bridge started"', flush=True)
    while True:
        try:
            data = call(token, "getUpdates", {"offset": offset, "timeout": 30}, timeout=40)
            for update in data.get("result", []):
                offset = update["update_id"] + 1
                msg = update.get("message") or {}
                chat_id = str((msg.get("chat") or {}).get("id", ""))
                text = msg.get("text", "")
                if chat_id not in allow or not text:
                    continue
                with open(log_path, "a", encoding="utf-8") as f:
                    f.write(
                        json.dumps(
                            {"chat_id": chat_id, "text": text, "date": msg.get("date")},
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                print('level=info msg="message received"', flush=True)
                try:
                    reply = handle(handler_cmd, text)
                except Exception as exc:
                    reply = f"처리 실패: {exc}"
                if reply:
                    send_message(reply, chat_id=chat_id, token=token)
                    print('level=info msg="reply sent"', flush=True)
        except Exception as exc:  # keep polling; transient network errors are normal
            print(f'level=warn msg="poll failed: {exc}"', flush=True)
            time.sleep(5)


def build_parser():
    parser = argparse.ArgumentParser(description="Unified Telegram bot (send-only or single-poller bridge).")
    parser.add_argument("--send", metavar="TEXT", help="Send a single message and exit.")
    parser.add_argument("--chat-id", metavar="ID", help="Override destination chat id for --send.")
    parser.add_argument("--env-file", metavar="PATH", help="Fallback .env file path (default: TELEGRAM_ENV_FILE or ./.env).")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    cfg = load_config(env_file=args.env_file)
    if args.send is not None:
        chat_id = args.chat_id or cfg["chat_id"]
        if not cfg["token"] or not chat_id:
            print('level=error msg="missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID"', file=sys.stderr)
            return 1
        return 0 if send_message(args.send, chat_id=chat_id, token=cfg["token"]) else 1

    if not cfg["token"] or not cfg["allow"]:
        print('level=error msg="missing TELEGRAM_BOT_TOKEN or TELEGRAM_ALLOW_CHAT_IDS"', file=sys.stderr)
        return 1
    poll(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
