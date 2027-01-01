# silent-log-exception: CLI shim forwarding PowerShell stdout/stderr to remote-mcp
"""Allowlisted web widget launcher shim for remote-mcp (--target / --url)."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ALLOWED_TARGETS = ("home-assistant", "youtube")
PS_SCRIPT = Path(__file__).resolve().parent / "launch-widget.ps1"
TRAY_CONFIG = Path(__file__).resolve().parents[1] / "tray-config.json"


def _configured_url(target: str) -> str:
    """POSIX 폴백에서 쓸 기본 URL (tray-config.json / 환경변수)."""
    try:
        cfg = json.loads(TRAY_CONFIG.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        cfg = {}
    if target == "youtube":
        return str((cfg.get("youtube") or {}).get("url") or "")
    return str(((cfg.get("homeAssistant") or {}).get("url"))
               or os.environ.get("HOME_ASSISTANT_URL") or "")


def _launch_posix(target: str, url: str) -> int:
    """Windows PowerShell 위젯 실행기의 POSIX 대응: platform_ops.open_web_widget."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import platform_ops  # noqa: PLC0415
    title = "YouTube" if target == "youtube" else "Home Assistant"
    result = platform_ops.open_web_widget(url or _configured_url(target), title_pattern=title,
                                          match_tab=(target == "youtube"))
    if result.get("message"):
        print(result["message"], file=sys.stderr)
    return 0 if result.get("ok") else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Open an allowlisted portrait web widget.")
    parser.add_argument("--target", required=True, choices=ALLOWED_TARGETS)
    parser.add_argument("--url", default="")
    args = parser.parse_args(argv)

    if sys.platform != "win32":
        return _launch_posix(args.target, args.url)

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
