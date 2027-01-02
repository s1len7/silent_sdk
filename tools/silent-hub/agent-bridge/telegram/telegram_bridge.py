#!/usr/bin/env python3
"""Unified Telegram bot utility (stdlib only): send/manage everywhere, poll in one place.

Credential resolution order (exact item/key names):
  1. Bitwarden CLI (`bw`), when installed and `BW_SESSION` is unlocked
  2. `.env` file (`--env-file`, `TELEGRAM_ENV_FILE`, or `./.env`)
  3. Process environment variables (`os.environ`) as final fallback

Important:
  Only ONE instance should run polling mode (`getUpdates`) per bot token to avoid HTTP 409 conflicts.
  All other actions (`--send`, `--edit`, `--delete`, `--cleanup`, `--pin`, `--unpin`, `--react`,
  `--typing`, `--file`, `--photo`, `--commands`) are safe to run from multiple hosts.
"""
# message-format-exception: split-only helper; send_message keeps the caller-supplied text unchanged
import argparse
import json
import mimetypes
import os
import pathlib
import shlex
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid

# 공용 메시지 양식 모듈(tools/message-format)을 불러온다
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "message-format"))
import message_format  # noqa: E402

# 공용 로그 라이브러리(tools/silent-log)의 회전 상한을 JSONL 기록에도 적용한다.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "silent-log"))
import silent_log  # noqa: E402

UNIFIED_KEYS = (
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_CHAT_ID",
    "TELEGRAM_ALLOW_CHAT_IDS",
    "TELEGRAM_HANDLER_CMD",
    "TELEGRAM_LOG",
    "TELEGRAM_SENT_LOG",
)
DELETE_WINDOW_SECONDS = 48 * 3600


def default_state_path(name):
    """Runtime state lives in tools/silent-hub/agent-bridge/telegram/state/ (gitignored)."""
    return str(pathlib.Path(__file__).resolve().parent / "state" / name)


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
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def _bw_get_value(item_name, session=None, bw_cmd=None, timeout=15):
    """Read a secret from Bitwarden CLI by exact item name (login.password, then notes)."""
    bw = bw_cmd or shutil.which("bw")
    sess = session if session is not None else os.environ.get("BW_SESSION", "")
    if not bw or not sess:
        return ""
    env = dict(os.environ, BW_SESSION=sess)
    try:
        proc = subprocess.run(
            [bw, "get", "item", item_name],
            capture_output=True, text=True, timeout=timeout, env=env,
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
    return str(item.get("notes", "")).strip()


def _bw_available(bw_cmd=None, session=None):
    return bool((bw_cmd or shutil.which("bw")) and (session if session is not None else os.environ.get("BW_SESSION", "")))


def load_config(env_file=None, bw_cmd=None, bw_session=None):
    """Resolve unified Telegram config: Bitwarden -> .env -> os.environ."""
    chosen_env = env_file or os.environ.get("TELEGRAM_ENV_FILE") or ".env"
    file_values = parse_env_file(chosen_env)
    use_bw = _bw_available(bw_cmd=bw_cmd, session=bw_session)

    resolved = {}
    for key in UNIFIED_KEYS:
        val = _bw_get_value(key, session=bw_session, bw_cmd=bw_cmd) if use_bw else ""
        resolved[key] = (val or file_values.get(key, "") or os.environ.get(key, "")).strip()

    allow = [c.strip() for c in resolved["TELEGRAM_ALLOW_CHAT_IDS"].split(",") if c.strip()]
    chat_id = resolved["TELEGRAM_CHAT_ID"] or (allow[0] if allow else "")
    return {
        "token": resolved["TELEGRAM_BOT_TOKEN"],
        "chat_id": chat_id,
        "allow": allow,
        "handler": resolved["TELEGRAM_HANDLER_CMD"],
        "log": resolved["TELEGRAM_LOG"] or default_state_path("messages.jsonl"),
        "sent_log": resolved["TELEGRAM_SENT_LOG"] or default_state_path("sent.jsonl"),
        "env_file": str(chosen_env),
    }


def call(token, method, payload, timeout=40):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def call_multipart(token, method, fields, file_field, file_path, timeout=60):
    """Send multipart/form-data using stdlib only (for sendDocument / sendPhoto)."""
    path = pathlib.Path(file_path)
    boundary = f"----telegrambridge{uuid.uuid4().hex}"
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    chunks = []
    for k, v in fields.items():
        if v is None or v == "":
            continue
        chunks.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8")
        )
    chunks.append(
        (
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"{file_field}\"; filename=\"{path.name}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n"
        ).encode("utf-8")
        + path.read_bytes()
        + b"\r\n"
    )
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _append_jsonl(path, record):
    """JSONL 기록을 공용 silent-log 상한(1 MB × 3개 보관, 회전본 14일)으로 회전하며 추가한다."""
    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    silent_log.rotate_if_needed(str(target))
    with target.open("a", encoding="utf-8") as f:  # silent-log-exception: JSONL record, not a logfmt log
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _record_sent(sent_log, chat_id, message_id, now=None):
    if not sent_log or not message_id:
        return
    rec = {"chat_id": str(chat_id), "message_id": int(message_id), "ts": int(now if now is not None else time.time())}
    _append_jsonl(sent_log, rec)


def _resolve_target(chat_id=None, token=None, env_file=None):
    if token and chat_id:
        return token, str(chat_id), default_state_path("sent.jsonl")
    cfg = load_config(env_file=env_file)
    return token or cfg["token"], str(chat_id or cfg["chat_id"]), cfg["sent_log"]


def split_text(text, limit=4096):
    """Split text into chunks of at most limit chars, preferring newline boundaries."""
    if len(text) <= limit:
        return [text]
    return message_format.split_message(text, limit, boundary="newline", drop_blank=False)


def send_message(text, chat_id=None, token=None, env_file=None, timeout=30,
                 silent=False, reply_to=None, sent_log=None):
    """Send a Telegram message, auto-splitting at 4096 chars. Returns True if all chunks succeed."""
    token, chat_id, default_log = _resolve_target(chat_id, token, env_file)
    if not token or not chat_id:
        return False
    log_path = sent_log if sent_log is not None else default_log
    ok_all = True
    for idx, body in enumerate(split_text(text, 4096)):
        payload = {"chat_id": chat_id, "text": body}
        if silent:
            payload["disable_notification"] = True
        if reply_to and idx == 0:
            payload["reply_to_message_id"] = int(reply_to)
        result = call(token, "sendMessage", payload, timeout=timeout)
        if result.get("ok"):
            msg_id = (result.get("result") or {}).get("message_id")
            _record_sent(log_path, chat_id, msg_id)
        else:
            ok_all = False
    return ok_all


def edit_message(message_id, text, chat_id=None, token=None, env_file=None, timeout=30):
    token, chat_id, _ = _resolve_target(chat_id, token, env_file)
    if not token or not chat_id:
        return False
    body = text if len(text) <= 4096 else text[:4093] + "..."
    result = call(token, "editMessageText", {"chat_id": chat_id, "message_id": int(message_id), "text": body}, timeout=timeout)
    return bool(result.get("ok"))


def delete_message(message_id, chat_id=None, token=None, env_file=None, timeout=30):
    token, chat_id, _ = _resolve_target(chat_id, token, env_file)
    if not token or not chat_id:
        return False
    result = call(token, "deleteMessage", {"chat_id": chat_id, "message_id": int(message_id)}, timeout=timeout)
    return bool(result.get("ok"))


def cleanup_sent(chat_id=None, token=None, env_file=None, sent_log=None, max_age_seconds=DELETE_WINDOW_SECONDS, now=None):
    """Bulk-delete recorded messages within the 48h Bot API window (chunks of 100)."""
    token, chat_id, default_log = _resolve_target(chat_id, token, env_file)
    log_path = pathlib.Path(sent_log if sent_log is not None else default_log)
    if not token or not chat_id or not log_path.is_file():
        return {"deleted": 0, "skipped": 0}
    ts_now = int(now if now is not None else time.time())
    keep, targets = [], []
    for raw in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not raw.strip():
            continue
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if str(rec.get("chat_id")) == chat_id and ts_now - int(rec.get("ts", 0)) <= max_age_seconds:
            targets.append(int(rec["message_id"]))
        else:
            keep.append(rec)
    deleted = 0
    for i in range(0, len(targets), 100):
        chunk = targets[i:i + 100]
        res = call(token, "deleteMessages", {"chat_id": chat_id, "message_ids": chunk}, timeout=30)
        if res.get("ok"):
            deleted += len(chunk)
    log_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep), encoding="utf-8")
    return {"deleted": deleted, "skipped": len(keep)}


def pin_message(message_id, chat_id=None, token=None, env_file=None, silent=False):
    token, chat_id, _ = _resolve_target(chat_id, token, env_file)
    if not token or not chat_id:
        return False
    payload = {"chat_id": chat_id, "message_id": int(message_id)}
    if silent:
        payload["disable_notification"] = True
    return bool(call(token, "pinChatMessage", payload, timeout=30).get("ok"))


def unpin_message(target, chat_id=None, token=None, env_file=None):
    token, chat_id, _ = _resolve_target(chat_id, token, env_file)
    if not token or not chat_id:
        return False
    if str(target).lower() == "all":
        return bool(call(token, "unpinAllChatMessages", {"chat_id": chat_id}, timeout=30).get("ok"))
    return bool(call(token, "unpinChatMessage", {"chat_id": chat_id, "message_id": int(target)}, timeout=30).get("ok"))


def react_message(message_id, emoji, chat_id=None, token=None, env_file=None):
    token, chat_id, _ = _resolve_target(chat_id, token, env_file)
    if not token or not chat_id:
        return False
    reaction = [{"type": "emoji", "emoji": emoji}] if emoji else []
    payload = {"chat_id": chat_id, "message_id": int(message_id), "reaction": reaction}
    return bool(call(token, "setMessageReaction", payload, timeout=30).get("ok"))


def send_chat_action(action="typing", chat_id=None, token=None, env_file=None):
    token, chat_id, _ = _resolve_target(chat_id, token, env_file)
    if not token or not chat_id:
        return False
    return bool(call(token, "sendChatAction", {"chat_id": chat_id, "action": action}, timeout=15).get("ok"))


def send_media(kind, file_path, caption="", chat_id=None, token=None, env_file=None, silent=False, sent_log=None):
    """Send a local file ('file' -> sendDocument) or image ('photo' -> sendPhoto)."""
    token, chat_id, default_log = _resolve_target(chat_id, token, env_file)
    if not token or not chat_id:
        return False
    method, field = ("sendPhoto", "photo") if kind == "photo" else ("sendDocument", "document")
    fields = {"chat_id": chat_id, "caption": caption[:1024] if caption else ""}
    if silent:
        fields["disable_notification"] = "true"
    res = call_multipart(token, method, fields, field, file_path)
    if res.get("ok"):
        msg_id = (res.get("result") or {}).get("message_id")
        _record_sent(sent_log if sent_log is not None else default_log, chat_id, msg_id)
        return True
    return False


def set_commands(spec, token=None, env_file=None):
    """Register bot menu commands from 'cmd:desc,cmd2:desc2' or a JSON file."""
    cfg_token = token or load_config(env_file=env_file)["token"]
    if not cfg_token:
        return False
    p = pathlib.Path(spec)
    if p.is_file():
        commands = json.loads(p.read_text(encoding="utf-8"))
    else:
        commands = []
        for entry in spec.split(","):
            entry = entry.strip()
            if not entry or ":" not in entry:
                continue
            cmd, _, desc = entry.partition(":")
            commands.append({"command": cmd.strip().lstrip("/"), "description": desc.strip()})
    return bool(call(cfg_token, "setMyCommands", {"commands": commands}, timeout=30).get("ok"))


def handle(handler_cmd, text):
    if not handler_cmd:
        return None
    result = subprocess.run(
        shlex.split(handler_cmd), input=text, capture_output=True, text=True, timeout=300,
    )
    return (result.stdout or result.stderr).strip() or None


def poll(cfg):
    token, allow, handler_cmd = cfg["token"], cfg["allow"], cfg["handler"]
    log_path, sent_log = cfg["log"], cfg["sent_log"]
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
                _append_jsonl(log_path, {"chat_id": chat_id, "text": text, "date": msg.get("date")})
                print('level=info msg="message received"', flush=True)
                try:
                    reply = handle(handler_cmd, text)
                except Exception as exc:
                    reply = f"처리 실패: {exc}"
                if reply:
                    send_message(reply, chat_id=chat_id, token=token, sent_log=sent_log)
                    print('level=info msg="reply sent"', flush=True)
        except Exception as exc:
            print(f'level=warn msg="poll failed: {exc}"', flush=True)
            time.sleep(5)


def build_parser():
    p = argparse.ArgumentParser(description="Unified Telegram bot (send/manage or single-poller bridge).")
    p.add_argument("--chat-id", metavar="ID", help="Override destination chat id.")
    p.add_argument("--env-file", metavar="PATH", help="Fallback .env file path (default: TELEGRAM_ENV_FILE or ./.env).")
    p.add_argument("--sent-log", metavar="PATH", help="Override sent.jsonl path.")
    p.add_argument("--silent", action="store_true", help="Send/pin without notification sound.")
    p.add_argument("--reply-to", type=int, metavar="MSG_ID", help="Reply to a message id (--send).")
    p.add_argument("--caption", default="", help="Optional caption for --file / --photo.")

    act = p.add_mutually_exclusive_group()
    act.add_argument("--send", metavar="TEXT", help="Send a text message.")
    act.add_argument("--edit", nargs=2, metavar=("MSG_ID", "TEXT"), help="Edit an existing message.")
    act.add_argument("--delete", metavar="MSG_ID", help="Delete one message.")
    act.add_argument("--cleanup", action="store_true", help="Bulk-delete recorded messages within 48h.")
    act.add_argument("--pin", metavar="MSG_ID", help="Pin a message.")
    act.add_argument("--unpin", metavar="MSG_ID_OR_ALL", help="Unpin a message id or 'all'.")
    act.add_argument("--react", nargs=2, metavar=("MSG_ID", "EMOJI"), help="Set emoji reaction on a message.")
    act.add_argument("--typing", nargs="?", const="typing", metavar="ACTION", help="Send chat action (default: typing).")
    act.add_argument("--file", metavar="PATH", help="Send a document file.")
    act.add_argument("--photo", metavar="PATH", help="Send a photo image.")
    act.add_argument("--commands", metavar="SPEC", help="Set bot commands ('cmd:desc,...' or JSON file).")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    cfg = load_config(env_file=args.env_file)
    token = cfg["token"]
    chat_id = args.chat_id or cfg["chat_id"]
    sent_log = args.sent_log or cfg["sent_log"]

    if args.commands is not None:
        if not token:
            print('level=error msg="missing TELEGRAM_BOT_TOKEN"', file=sys.stderr)
            return 1
        return 0 if set_commands(args.commands, token=token) else 1

    has_chat_action = any(x is not None for x in (args.send, args.edit, args.delete, args.pin, args.unpin, args.react, args.typing, args.file, args.photo)) or args.cleanup
    if has_chat_action:
        if not token or not chat_id:
            print('level=error msg="missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID"', file=sys.stderr)
            return 1
        if args.send is not None:
            ok = send_message(args.send, chat_id=chat_id, token=token, silent=args.silent, reply_to=args.reply_to, sent_log=sent_log)
        elif args.edit is not None:
            ok = edit_message(args.edit[0], args.edit[1], chat_id=chat_id, token=token)
        elif args.delete is not None:
            ok = delete_message(args.delete, chat_id=chat_id, token=token)
        elif args.cleanup:
            summary = cleanup_sent(chat_id=chat_id, token=token, sent_log=sent_log)
            print(json.dumps(summary, ensure_ascii=False))
            ok = True
        elif args.pin is not None:
            ok = pin_message(args.pin, chat_id=chat_id, token=token, silent=args.silent)
        elif args.unpin is not None:
            ok = unpin_message(args.unpin, chat_id=chat_id, token=token)
        elif args.react is not None:
            ok = react_message(args.react[0], args.react[1], chat_id=chat_id, token=token)
        elif args.typing is not None:
            ok = send_chat_action(args.typing, chat_id=chat_id, token=token)
        elif args.file is not None:
            ok = send_media("file", args.file, caption=args.caption, chat_id=chat_id, token=token, silent=args.silent, sent_log=sent_log)
        else:
            ok = send_media("photo", args.photo, caption=args.caption, chat_id=chat_id, token=token, silent=args.silent, sent_log=sent_log)
        return 0 if ok else 1

    if not token or not cfg["allow"]:
        print('level=error msg="missing TELEGRAM_BOT_TOKEN or TELEGRAM_ALLOW_CHAT_IDS"', file=sys.stderr)
        return 1
    poll(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
