# silent-log-exception: CLI bridge forwarding muse-cli JSON stdout/stderr to remote-mcp
"""Allowlisted muse-cli wrapper for remote-mcp (no shell, no focus stealing)."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys

ALLOWED_CMDS = (
    "status",
    "chats",
    "history",
    "send",
    "search",
    "session-start",
    "session-rename",
    "tasks",
    "goals",
    "ideas",
    "unread",
)


def build_command(args: argparse.Namespace, exe: str = "muse-cli") -> list[str]:
    cmd = [exe, args.cmd]
    if args.thread:
        cmd.extend(["--thread", args.thread])
    if args.cmd == "send":
        if not args.text:
            raise ValueError("--text is required for send")
        cmd.append(args.text)
        if args.wait is not None:
            cmd.extend(["--wait", str(args.wait)])
    elif args.cmd == "search":
        if not args.text:
            raise ValueError("--text is required for search")
        cmd.append(args.text)
        if args.limit is not None:
            cmd.extend(["--limit", str(args.limit)])
    elif args.cmd in ("session-start", "session-rename"):
        if not args.title:
            raise ValueError("--title is required for session-start/session-rename")
        if args.cmd == "session-start":
            cmd.extend(["--title", args.title])
        else:
            cmd.append(args.title)
    elif args.cmd == "history" and args.limit is not None:
        cmd.extend(["--limit", str(args.limit)])
    return cmd


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Allowlisted muse-cli bridge for remote-mcp.")
    parser.add_argument("--cmd", required=True, choices=ALLOWED_CMDS)
    parser.add_argument("--thread", default="")
    parser.add_argument("--text", default="")
    parser.add_argument("--title", default="")
    parser.add_argument("--wait", type=int, default=None)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args(argv)

    exe = shutil.which("muse-cli") or "muse-cli"
    try:
        cmd = build_command(args, exe=exe)
    except ValueError as err:
        print(str(err), file=sys.stderr)
        return 2

    kwargs: dict[str, object] = {"capture_output": True, "text": True, "check": False}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

    proc = subprocess.run(cmd, **kwargs)
    if proc.stdout:
        print(proc.stdout, end="")
    if proc.stderr:
        print(proc.stderr, end="", file=sys.stderr)
    return int(proc.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
