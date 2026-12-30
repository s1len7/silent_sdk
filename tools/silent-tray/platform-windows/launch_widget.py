# silent-log-exception: CLI shim forwarding PowerShell stdout/stderr to remote-mcp
"""Allowlisted web widget launcher shim for remote-mcp (--target / --url)."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ALLOWED_TARGETS = ("home-assistant", "youtube")
PS_SCRIPT = Path(__file__).resolve().parent / "launch-widget.ps1"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Open an allowlisted portrait web widget.")
    parser.add_argument("--target", required=True, choices=ALLOWED_TARGETS)
    parser.add_argument("--url", default="")
    args = parser.parse_args(argv)

    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(PS_SCRIPT),
        "-Target",
        args.target,
    ]
    if args.url:
        cmd.extend(["-Url", args.url])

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
