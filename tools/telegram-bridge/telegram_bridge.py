#!/usr/bin/env python3
"""Generic Telegram bot in one file: receive messages and send messages.

The bot itself knows nothing about what replies mean. When a message
arrives, it runs the handler command (TELEGRAM_HANDLER_CMD), passes the
message text on stdin, and sends the command's stdout back as the reply.
Without a handler command it just logs messages and stays silent.

Run modes:
  python3 telegram_bridge.py             poll Telegram and reply via handler
  python3 telegram_bridge.py --send "hi"  send one message to the first allowed chat

Environment:
  TELEGRAM_BRIDGE_BOT_TOKEN  bot token (required)
  TELEGRAM_ALLOW_CHAT_IDS    comma-separated chat ids accepted (required)
  TELEGRAM_HANDLER_CMD       command run per message, text on stdin,
                             reply on stdout (optional)
  TELEGRAM_LOG               jsonl log path (default ./messages.jsonl)

Example handler (Reason Network agent):
  TELEGRAM_HANDLER_CMD="reason network hyeong-il/muse"
"""
import json
import os
import shlex
import subprocess
import sys
import time
import urllib.request

TOKEN = os.environ.get("TELEGRAM_BRIDGE_BOT_TOKEN", "")
ALLOW = [c.strip() for c in os.environ.get("TELEGRAM_ALLOW_CHAT_IDS", "").split(",") if c.strip()]
HANDLER = os.environ.get("TELEGRAM_HANDLER_CMD", "")
LOG = os.environ.get("TELEGRAM_LOG", "messages.jsonl")
API = f"https://api.telegram.org/bot{TOKEN}"


def call(method, payload):
    req = urllib.request.Request(
        f"{API}/{method}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.load(resp)


def send(text, chat_id=None):
    """Send a Telegram message. Returns True on success."""
    result = call("sendMessage", {"chat_id": chat_id or ALLOW[0], "text": text[:4096]})
    return bool(result.get("ok"))


def handle(text):
    """Run the handler command and return its reply, or None for silence."""
    if not HANDLER:
        return None
    result = subprocess.run(
        shlex.split(HANDLER), input=text,
        capture_output=True, text=True, timeout=300,
    )
    return (result.stdout or result.stderr).strip() or None


def poll():
    offset = 0
    print("level=info msg=\"telegram bridge started\"", flush=True)
    while True:
        try:
            data = call("getUpdates", {"offset": offset, "timeout": 30})
            for update in data.get("result", []):
                offset = update["update_id"] + 1
                msg = update.get("message") or {}
                chat_id = str((msg.get("chat") or {}).get("id", ""))
                text = msg.get("text", "")
                if chat_id not in ALLOW or not text:
                    continue
                with open(LOG, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"chat_id": chat_id, "text": text,
                                        "date": msg.get("date")}, ensure_ascii=False) + "\n")
                print("level=info msg=\"message received\"", flush=True)
                try:
                    reply = handle(text)
                except Exception as exc:
                    reply = f"처리 실패: {exc}"
                if reply:
                    send(reply, chat_id)
                    print("level=info msg=\"reply sent\"", flush=True)
        except Exception as exc:  # keep polling; transient network errors are normal
            print(f"level=warn msg=\"poll failed: {exc}\"", flush=True)
            time.sleep(5)


def main(argv):
    if not TOKEN or not ALLOW:
        print("level=error msg=\"missing TELEGRAM_BRIDGE_BOT_TOKEN or TELEGRAM_ALLOW_CHAT_IDS\"")
        return 1
    if len(argv) >= 3 and argv[1] == "--send":
        return 0 if send(argv[2]) else 1
    poll()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
