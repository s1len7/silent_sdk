# silent-log-exception: CLI bridge forwarding muse-cli JSON stdout/stderr to remote-mcp
"""Allowlisted muse-cli wrapper for remote-mcp (no shell, no focus stealing)."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys

ALLOWED_CMDS = (
    "status",
    # muse-cli 설치본의 방 목록 명령은 `threads`다. 옛 문서의 `chats`는 존재하지 않아
    # 허용 목록에 두면 exit 2로 조용히 실패한다.
    "threads",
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


def _configure_utf8_stdio() -> None:
    # muse-cli는 UTF-8로 출력한다. Windows 파이프 기본 인코딩(cp949)에서는
    # 한글·이모지를 그대로 내보내지 못하므로 UTF-8로 고정한다.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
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

    kwargs: dict[str, object] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "check": False,
    }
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
