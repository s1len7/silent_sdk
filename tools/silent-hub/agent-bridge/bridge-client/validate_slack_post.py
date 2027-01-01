#!/usr/bin/env python3
"""Guard script enforcing Slack thread-reply policy.

Every Slack post must specify either:
  --thread <request_ts>     when replying to an existing message
  --new-topic "<reason>"    when intentionally opening a new top-level topic

Exit code 0 = allowed, 2 = rejected.
"""
# silent-log-exception: CLI stdout output is the interface, not a log record
import argparse
import re
import sys

TS_RE = re.compile(r"^\d{10}\.\d{6}$")


def validate_post(thread_ts: str | None, new_topic: str | None) -> tuple[bool, str]:
    t = (thread_ts or "").strip()
    n = (new_topic or "").strip()
    if t and n:
        return False, "Specify only one of --thread or --new-topic, not both."
    if t:
        if not TS_RE.match(t):
            return False, f"Invalid Slack message ts format: {t!r} (expected e.g. 1798009017.062939)."
        return True, f"OK: thread reply to {t}"
    if n:
        if len(n) < 4:
            return False, "--new-topic reason is too short (at least 4 characters)."
        return True, f"OK: new top-level topic ({n})"
    return False, "BLOCKED: missing --thread <request_ts> or --new-topic \"<reason>\"."


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Slack post target before sending.")
    parser.add_argument("--thread", dest="thread_ts", help="Target request message ts")
    parser.add_argument("--new-topic", dest="new_topic", help="Reason for opening a new top-level message")
    args = parser.parse_args()
    ok, msg = validate_post(args.thread_ts, args.new_topic)
    print(msg, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:
        print(f"[fatal] {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
