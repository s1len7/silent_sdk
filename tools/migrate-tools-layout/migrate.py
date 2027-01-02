"""One-shot migration tool: move legacy tools/<tool>/ runtime files into .runtime/.

Default is dry-run. Pass --apply to actually move files and update .gitignore.
Never overwrites existing destination files.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_SILENT_LOG_DIR = _SCRIPT_DIR.parent / "silent-log"
if _SILENT_LOG_DIR.is_dir():
    sys.path.insert(0, str(_SILENT_LOG_DIR))

try:
    import silent_log  # type: ignore

    silent_log.configure(module="migrate-tools-layout", file="")

    def log_info(msg: str) -> None:
        silent_log.log("info", msg)

    def log_warn(msg: str) -> None:
        silent_log.log("warn", msg)
except Exception:
    from datetime import datetime

    def _fallback_log(level: str, msg: str) -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        print(f"{ts} [silent_sdk][migrate-tools-layout] [{level}] {msg}")

    def log_info(msg: str) -> None:
        _fallback_log("info", msg)

    def log_warn(msg: str) -> None:
        _fallback_log("warn", msg)


FOLDER_MAP = {
    "logs": "logs",
    "log": "logs",
    "state": "state",
    "cache": "state",
    "output": "output",
    "outputs": "output",
}

FILE_EXT_MAP = {
    ".log": "logs",
    ".jsonl": "logs",
}

SKIP_TOOLS = {"migrate-tools-layout", "silent-log"}


def plan_tool_moves(tool_dir: Path) -> list[tuple[Path, Path]]:
    """Return (src, dst) move pairs for a single tools/<tool>/ directory."""
    if not tool_dir.is_dir() or tool_dir.name in SKIP_TOOLS:
        return []
    runtime_dir = tool_dir / ".runtime"
    moves: list[tuple[Path, Path]] = []

    for entry in sorted(tool_dir.iterdir()):
        if entry.name == ".runtime" or entry.name == ".git" or entry.name == "tests":
            continue
        if entry.is_dir() and entry.name in FOLDER_MAP:
            bucket = FOLDER_MAP[entry.name]
            for child in sorted(entry.rglob("*")):
                if not child.is_file():
                    continue
                rel = child.relative_to(entry)
                moves.append((child, runtime_dir / bucket / rel))
        elif entry.is_file() and entry.suffix.lower() in FILE_EXT_MAP:
            bucket = FILE_EXT_MAP[entry.suffix.lower()]
            moves.append((entry, runtime_dir / bucket / entry.name))

    return moves


def ensure_gitignore(tool_dir: Path, *, apply: bool) -> bool:
    """Ensure .runtime/ is listed in tools/<tool>/.gitignore. Returns True if changed."""
    gi = tool_dir / ".gitignore"
    existing = gi.read_text(encoding="utf-8") if gi.exists() else ""
    lines = [line.strip() for line in existing.splitlines()]
    if ".runtime/" in lines or ".runtime" in lines:
        return False
    if apply:
        suffix = "\n" if existing and not existing.endswith("\n") else ""
        gi.write_text(f"{existing}{suffix}.runtime/\n", encoding="utf-8")
    return True


def migrate_all(tools_root: Path, *, apply: bool, only_tool: str | None = None) -> int:
    candidates = (
        [tools_root / only_tool]
        if only_tool
        else sorted(p for p in tools_root.iterdir() if p.is_dir())
    )
    planned = 0
    moved = 0
    skipped = 0
    gi_updates = 0

    for tool_dir in candidates:
        if not tool_dir.is_dir():
            log_warn(f"tool directory not found: {tool_dir.name}")
            continue
        moves = plan_tool_moves(tool_dir)
        if not moves:
            continue
        planned += len(moves)
        if ensure_gitignore(tool_dir, apply=apply):
            gi_updates += 1
            log_info(f"{'updated' if apply else 'would update'} .gitignore: tools/{tool_dir.name}/.gitignore")

        for src, dst in moves:
            rel_src = src.relative_to(tools_root)
            rel_dst = dst.relative_to(tools_root)
            if dst.exists():
                skipped += 1
                log_warn(f"skip existing destination: {rel_src} -> {rel_dst}")
                continue
            if apply:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
                moved += 1
                log_info(f"moved: {rel_src} -> {rel_dst}")
            else:
                log_info(f"would move: {rel_src} -> {rel_dst}")

        if apply:
            for folder_name in FOLDER_MAP:
                d = tool_dir / folder_name
                if d.is_dir():
                    try:
                        # Remove now-empty legacy folders bottom-up
                        for sub in sorted(d.rglob("*"), reverse=True):
                            if sub.is_dir() and not any(sub.iterdir()):
                                sub.rmdir()
                        if not any(d.iterdir()):
                            d.rmdir()
                    except OSError as exc:
                        log_warn(f"failed to remove empty legacy folder {d}: {exc}")

    mode = "apply" if apply else "dry-run"
    log_info(f"done mode={mode} planned={planned} moved={moved} skipped={skipped} gitignore_updates={gi_updates}")
    if not apply and planned > 0:
        log_info("rerun with --apply to move files")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Migrate legacy tools/<tool>/ logs/state/output into tools/<tool>/.runtime/."
    )
    parser.add_argument(
        "--tools-root",
        default=str(_SCRIPT_DIR.parent),
        help="path to tools/ directory (default: parent of this script)",
    )
    parser.add_argument(
        "--tool",
        default=None,
        help="limit migration to a single tool folder name",
    )
    parser.add_argument("--apply", action="store_true", help="actually move files")
    args = parser.parse_args(argv)
    return migrate_all(Path(args.tools_root).resolve(), apply=args.apply, only_tool=args.tool)


if __name__ == "__main__":
    raise SystemExit(main())
