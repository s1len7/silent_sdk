"""Discord 채널 메시지 전체 삭제 도구.

기본은 dry-run이다. --apply를 줘야 실제로 지운다.
최근 14일 이내 메시지는 100개씩 일괄 삭제하고, 그보다 오래된 메시지는
하나씩 지운다. 429·5xx는 DiscordRestClient가 재시도한다.
토큰은 환경변수에서만 읽고, 로그·예외에 값을 남기지 않는다.
"""
# silent-log-exception: CLI stdout output is the interface, not a log record

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "silent-hub", "agent-bridge", "discord")))

from bridge import DiscordAPIError, DiscordRestClient  # noqa: E402

BULK_LIMIT = 100
# 14일 경계에서 삭제 도중 만료돼 bulk-delete가 거부되지 않도록 1시간 여유를 둔다.
BULK_MAX_AGE = timedelta(days=13, hours=23)


def _timestamp(message: dict) -> datetime:
    raw = str(message["timestamp"]).replace("Z", "+00:00")
    return datetime.fromisoformat(raw)


def _split_batch(messages, now: datetime):
    """최근 14일 이내와 오래된 메시지로 나눈다."""
    cutoff = now - BULK_MAX_AGE
    recent = [m for m in messages if _timestamp(m) > cutoff]
    individual = [m for m in messages if _timestamp(m) <= cutoff]
    return recent, individual


def _chunks(items, size: int):
    for index in range(0, len(items), size):
        yield items[index:index + size]


def iter_pages(client, channel_id: str, page_size: int, max_messages: int):
    """최신부터 과거로 페이지를 넘긴다. max_messages가 0보다 크면 그 수에서 멈춘다."""
    before = None
    seen = 0
    while True:
        batch = client.get_channel_messages(channel_id, limit=page_size, before=before)
        if not batch:
            return
        yield batch
        seen += len(batch)
        if max_messages and seen >= max_messages:
            return
        if len(batch) < page_size:
            return
        before = batch[-1]["id"]


def run_purge(
    client,
    channel_id: str,
    *,
    apply: bool,
    max_messages: int = 0,
    page_size: int = 100,
    log=print,
) -> int:
    total = 0
    bulk_count = 0
    individual_count = 0
    failures = 0
    now = datetime.now(timezone.utc)

    for batch in iter_pages(client, channel_id, page_size, max_messages):
        if max_messages and total + len(batch) > max_messages:
            batch = batch[: max_messages - total]
        recent, individual = _split_batch(batch, now)
        total += len(batch)
        bulk_count += len(recent)
        individual_count += len(individual)

        if apply:
            for index, ids in enumerate(_chunks(recent, BULK_LIMIT), 1):
                if len(ids) == 1:
                    # Discord bulk-delete API requires 2-100 message IDs; delete single item directly.
                    single = ids[0]
                    try:
                        client.request(
                            "DELETE",
                            f"/channels/{channel_id}/messages/{single['id']}",
                            max_retries=2,
                        )
                        log("single delete (recent=1): 1 message")
                    except DiscordAPIError as exc:
                        failures += 1
                        log(f"individual delete failed: HTTP {exc.status}: {exc.detail[:200]}")
                    continue
                try:
                    client.request(
                        "POST",
                        f"/channels/{channel_id}/messages/bulk-delete",
                        body={"messages": [m["id"] for m in ids]},
                    )
                    log(f"bulk delete {index}: {len(ids)} messages")
                except DiscordAPIError as exc:
                    failures += 1
                    log(f"bulk delete failed: HTTP {exc.status}: {exc.detail[:200]}")

            for index, message in enumerate(individual, 1):
                try:
                    client.request(
                        "DELETE",
                        f"/channels/{channel_id}/messages/{message['id']}",
                        max_retries=2,
                    )
                    if index % 50 == 0:
                        log(f"individual delete {index}/{len(individual)}")
                except DiscordAPIError as exc:
                    failures += 1
                    log(f"individual delete failed: HTTP {exc.status}: {exc.detail[:200]}")

        if len(batch) < page_size:
            break

    log(f"messages scanned: {total}")
    log(f"bulk delete targets: {bulk_count}")
    log(f"individual delete targets: {individual_count}")
    if not apply:
        log("dry-run: nothing was deleted. rerun with --apply to delete.")
        return 0
    log(f"done: failures={failures}")
    return 1 if failures else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Delete every message in a Discord channel. Dry-run unless --apply."
    )
    parser.add_argument("--channel", required=True, help="channel ID")
    parser.add_argument(
        "--token-env",
        default="DISCORD_BOT_TOKEN",
        help="environment variable that holds the bot token (default: DISCORD_BOT_TOKEN)",
    )
    parser.add_argument("--apply", action="store_true", help="actually delete messages")
    parser.add_argument("--page-size", type=int, default=100, help="messages per page (1-100)")
    parser.add_argument(
        "--max-messages",
        type=int,
        default=0,
        help="stop after this many messages (0 = no limit)",
    )
    args = parser.parse_args(argv)

    if not 1 <= args.page_size <= 100:
        print("error: --page-size must be between 1 and 100", file=sys.stderr)
        return 2
    if args.max_messages < 0:
        print("error: --max-messages must be 0 or greater", file=sys.stderr)
        return 2

    token = os.environ.get(args.token_env)
    if not token:
        print(
            f"error: environment variable {args.token_env} is not set. "
            "Load the bot token through the existing secret loader first.",
            file=sys.stderr,
        )
        return 2

    client = DiscordRestClient(token)
    try:
        return run_purge(
            client,
            args.channel,
            apply=args.apply,
            max_messages=args.max_messages,
            page_size=args.page_size,
        )
    except DiscordAPIError as exc:
        if exc.status == 401:
            print("error: token rejected (HTTP 401). check the bot token.", file=sys.stderr)
        elif exc.status == 403:
            print(
                "error: missing permission (HTTP 403). "
                "need Manage Messages and Read Message History.",
                file=sys.stderr,
            )
        elif exc.status == 404:
            print("error: channel not found (HTTP 404). check the channel ID.", file=sys.stderr)
        else:
            print(f"error: Discord API HTTP {exc.status}: {exc.detail[:200]}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())