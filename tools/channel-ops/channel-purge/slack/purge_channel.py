"""Slack 채널 메시지 전체 삭제 도구 (스레드 답글 포함).

기본은 dry-run이다. --apply를 줘야 실제로 지운다.
Slack에는 일괄 삭제 API가 없어 스레드 답글(conversations.replies)을 먼저 지운 뒤
부모 메시지를 하나씩 지운다.
토큰은 환경변수(예: SLACK_USER_TOKEN, xoxp-)에서만 읽고 로그·예외에 값을 남기지 않는다.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SLACK_API = "https://slack.com/api"


class SlackAPIError(RuntimeError):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


class SlackClient:
    def __init__(self, token: str, delay_seconds: float = 0.08):
        self.token = token
        self.delay_seconds = delay_seconds

    def call(self, method: str, params: dict | None = None, *, post: bool = False) -> dict:
        data = None
        url = f"{SLACK_API}/{method}"
        headers = {"Authorization": f"Bearer {self.token}"}
        if post:
            headers["Content-Type"] = "application/json; charset=utf-8"
            data = json.dumps(params or {}).encode("utf-8")
        elif params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, data=data, method="POST" if post else "GET", headers=headers)
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                if not payload.get("ok"):
                    err = str(payload.get("error") or "unknown_error")
                    if err == "ratelimited" and attempt < 3:
                        retry_after = float(resp.headers.get("Retry-After") or 1.0)
                        time.sleep(max(0.5, retry_after))
                        continue
                    raise SlackAPIError(err)
                return payload
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and attempt < 3:
                    retry_after = float(exc.headers.get("Retry-After") or 1.0)
                    time.sleep(max(0.5, retry_after))
                    continue
                raise SlackAPIError(f"http_{exc.code}", exc.reason) from exc
        raise SlackAPIError("ratelimited")

    def history(self, channel_id: str, limit: int = 100, cursor: str | None = None) -> dict:
        params = {"channel": channel_id, "limit": str(limit)}
        if cursor:
            params["cursor"] = cursor
        return self.call("conversations.history", params)

    def replies(self, channel_id: str, ts: str, limit: int = 200, cursor: str | None = None) -> dict:
        params = {"channel": channel_id, "ts": ts, "limit": str(limit)}
        if cursor:
            params["cursor"] = cursor
        return self.call("conversations.replies", params)

    def delete_message(self, channel_id: str, ts: str) -> None:
        self.call("chat.delete", {"channel": channel_id, "ts": ts}, post=True)
        if self.delay_seconds > 0:
            time.sleep(self.delay_seconds)


def _iter_history(client, channel_id: str, page_size: int):
    cursor = None
    while True:
        res = client.history(channel_id, limit=page_size, cursor=cursor)
        batch = res.get("messages") or []
        if batch:
            yield batch
        meta = res.get("response_metadata") or {}
        cursor = (meta.get("next_cursor") or "").strip()
        if not cursor or not res.get("has_more"):
            return


def _collect_reply_timestamps(client, channel_id: str, parent_ts: str) -> list[str]:
    cursor = None
    out: list[str] = []
    while True:
        res = client.replies(channel_id, parent_ts, cursor=cursor)
        for item in res.get("messages") or []:
            ts = str(item.get("ts") or "")
            if ts and ts != parent_ts:
                out.append(ts)
        meta = res.get("response_metadata") or {}
        cursor = (meta.get("next_cursor") or "").strip()
        if not cursor or not res.get("has_more"):
            return out


def run_purge(
    client,
    channel_id: str,
    *,
    apply: bool,
    max_messages: int = 0,
    page_size: int = 100,
    log=print,
) -> int:
    parents = 0
    replies = 0
    failures = 0

    for batch in _iter_history(client, channel_id, page_size):
        for msg in batch:
            ts = str(msg.get("ts") or "")
            if not ts:
                continue
            if max_messages and (parents + replies) >= max_messages:
                break
            reply_ts_list: list[str] = []
            if int(msg.get("reply_count") or 0) > 0:
                reply_ts_list = _collect_reply_timestamps(client, channel_id, ts)
            replies += len(reply_ts_list)
            parents += 1
            if apply:
                for rts in reply_ts_list:
                    try:
                        client.delete_message(channel_id, rts)
                    except SlackAPIError as exc:
                        failures += 1
                        log(f"reply delete failed ({rts}): {exc.code}")
                try:
                    client.delete_message(channel_id, ts)
                except SlackAPIError as exc:
                    failures += 1
                    log(f"message delete failed ({ts}): {exc.code}")
        if max_messages and (parents + replies) >= max_messages:
            break

    log(f"parents scanned: {parents}")
    log(f"replies scanned: {replies}")
    if not apply:
        log("dry-run: nothing was deleted. rerun with --apply to delete.")
        return 0
    log(f"done: failures={failures}")
    return 1 if failures else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Delete every message (including thread replies) in a Slack channel. Dry-run unless --apply."
    )
    parser.add_argument("--channel", required=True, help="channel ID")
    parser.add_argument(
        "--token-env",
        default="SLACK_USER_TOKEN",
        help="environment variable that holds the user token (xoxp-)",
    )
    parser.add_argument("--apply", action="store_true", help="actually delete messages")
    parser.add_argument("--page-size", type=int, default=100, help="messages per page (1-200)")
    parser.add_argument(
        "--max-messages",
        type=int,
        default=0,
        help="stop after this many messages (0 = no limit)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.08,
        help="seconds to sleep between deletions (default: 0.08)",
    )
    args = parser.parse_args(argv)

    token = os.environ.get(args.token_env)
    if not token:
        print(
            f"error: environment variable {args.token_env} is not set. "
            "Load the user token (xoxp-) first.",
            file=sys.stderr,
        )
        return 2

    client = SlackClient(token, delay_seconds=max(0.0, args.delay))
    try:
        return run_purge(
            client,
            args.channel,
            apply=args.apply,
            max_messages=max(0, args.max_messages),
            page_size=max(1, min(200, args.page_size)),
        )
    except SlackAPIError as exc:
        print(f"error: Slack API {exc.code}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
