# silent-log-exception: repo-doctor --prune-tmp report stdout output (read by humans)
"""repo-doctor --prune-tmp: report (and with --apply, delete) expired tmp/<work>/ folders.

The default mode is a dry-run report: expired folders are listed with their age and size
and nothing is deleted. Actual deletion happens only when --apply is passed alongside
--prune-tmp. This check is manual-only and is not wired into CI, hooks, or schedules.

Protected entries (never reported as expired, never deleted):
- tmp/reports/ and tmp/logs/
- hidden entries such as .gitkeep
- the tmp/ root itself

Symlinks are never followed: a symlinked tmp/ refuses to run, symlinked entries are
skipped, and every delete target is re-checked with resolve().is_relative_to(tmp/).
"""
from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import stat
import sys
import time

DEFAULT_TTL_DAYS = 7
PROTECTED_NAMES = frozenset({"reports", "logs"})
DAY_SECONDS = 86400


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="doctor.py --prune-tmp",
        description=(
            "Report tmp/<work>/ folders older than the TTL (default: dry-run, nothing "
            "deleted). Pass --apply to delete the expired folders."
        ),
    )
    parser.add_argument(
        "root",
        nargs="?",
        default=None,
        help="repository root (default: two levels above tools/repo-doctor)",
    )
    # Accepted so main() can receive the raw doctor.py argv unchanged.
    parser.add_argument("--prune-tmp", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="delete expired folders (default is a report-only dry-run)",
    )
    parser.add_argument(
        "--ttl-days",
        type=int,
        default=DEFAULT_TTL_DAYS,
        help=f"TTL in days (default: {DEFAULT_TTL_DAYS})",
    )
    return parser


def _format_size(num_bytes):
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def _walk_stats(path):
    """Return (newest_mtime, total_size) without following symlinks."""
    try:
        newest = path.lstat().st_mtime
    except OSError:
        return 0.0, 0
    total = 0
    for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
        for name in dirnames + filenames:
            child = os.path.join(dirpath, name)
            try:
                st = os.lstat(child)
            except OSError:  # 스캔 중 사라진 항목은 통계에서 건너뛴다.
                continue
            if st.st_mtime > newest:
                newest = st.st_mtime
            if stat.S_ISREG(st.st_mode):
                total += st.st_size
    return newest, total


def _safe_to_delete(entry, tmp_resolved):
    """True only for a real directory strictly inside the resolved tmp/ root."""
    if entry.is_symlink():
        return False
    try:
        resolved = entry.resolve()
    except OSError:
        return False
    if resolved == tmp_resolved:
        return False
    if not resolved.is_relative_to(tmp_resolved):
        return False
    return resolved.is_dir()


def run(root, apply=False, ttl_days=DEFAULT_TTL_DAYS, now=None, out=None):
    """Prune or report tmp/ entries under root. Returns the process exit code."""
    out = sys.stdout if out is None else out
    now = time.time() if now is None else now
    tmp_dir = pathlib.Path(root) / "tmp"
    mode = "apply — deleting expired entries" if apply else "dry-run — nothing deleted"
    print(f"tmp prune: {tmp_dir} (TTL {ttl_days} days, {mode})", file=out)

    if tmp_dir.is_symlink():
        print(f"error: tmp/ is a symlink ({tmp_dir}); refusing to prune", file=out)
        return 1
    if not tmp_dir.exists() or not tmp_dir.is_dir():
        print("tmp/ not found — nothing to prune", file=out)
        return 0

    tmp_resolved = tmp_dir.resolve()
    cutoff_seconds = ttl_days * DAY_SECONDS
    expired_count = 0
    expired_bytes = 0
    deleted_count = 0
    deleted_bytes = 0
    failed_count = 0
    kept_count = 0
    protected_count = 0
    skipped_count = 0

    for entry in sorted(tmp_dir.iterdir(), key=lambda p: p.name):
        rel = f"tmp/{entry.name}"
        if entry.name.startswith(".") or entry.name in PROTECTED_NAMES:
            protected_count += 1
            continue
        if entry.is_symlink():
            print(f"- skipped symlink: {rel} (symlink not followed)", file=out)
            skipped_count += 1
            continue
        if not entry.is_dir():
            kept_count += 1
            continue
        try:
            resolved = entry.resolve()
        except OSError:
            resolved = None
        if resolved is None or not resolved.is_relative_to(tmp_resolved):
            print(f"- skipped outside tmp/: {rel} (path escapes tmp/)", file=out)
            skipped_count += 1
            continue

        newest, size = _walk_stats(entry)
        age_seconds = now - newest
        age_days = age_seconds / DAY_SECONDS if age_seconds > 0 else 0.0
        if age_seconds <= cutoff_seconds:
            kept_count += 1
            continue

        expired_count += 1
        expired_bytes += size
        age_text = f"{age_days:.1f} days old"
        if not apply:
            print(f"- expired: {rel} — {age_text}, {_format_size(size)}", file=out)
            continue

        if not _safe_to_delete(entry, tmp_resolved):
            print(f"- skipped unsafe target: {rel} (not a real directory inside tmp/)", file=out)
            skipped_count += 1
            expired_count -= 1
            expired_bytes -= size
            continue
        try:
            shutil.rmtree(entry)
        except OSError as exc:
            print(f"- failed: {rel} — {_format_size(size)} ({exc})", file=out)
            failed_count += 1
            continue
        deleted_count += 1
        deleted_bytes += size
        print(f"- deleted: {rel} — {age_text}, {_format_size(size)}", file=out)

    print(
        "protected: tmp/reports, tmp/logs, hidden entries (.gitkeep) are never pruned",
        file=out,
    )
    if apply:
        print(
            f"summary: {deleted_count} deleted ({_format_size(deleted_bytes)}), "
            f"{failed_count} failed, {expired_count} expired ({_format_size(expired_bytes)}), "
            f"{kept_count} kept, {protected_count} protected, {skipped_count} skipped",
            file=out,
        )
    else:
        print(
            f"summary: {expired_count} expired ({_format_size(expired_bytes)}), "
            f"{kept_count} kept, {protected_count} protected, {skipped_count} skipped",
            file=out,
        )
        if expired_count:
            print("run again with --apply to delete the expired entries", file=out)
    return 1 if failed_count else 0


def main(argv=None):
    args = _build_parser().parse_args(argv)
    if args.ttl_days <= 0:
        print("error: --ttl-days must be a positive integer", file=sys.stderr)
        return 2
    root = pathlib.Path(args.root) if args.root else pathlib.Path(__file__).resolve().parents[2]
    return run(root, apply=args.apply, ttl_days=args.ttl_days)
