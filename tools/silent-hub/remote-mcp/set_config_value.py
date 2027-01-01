#!/usr/bin/env python3
"""Safely update one non-secret key in a gitignored tools/*/config.json file."""
# silent-log-exception: CLI stdout output is the interface, not a log record

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
BLOCKED_KEY_RE = re.compile(
    r"(token|secret|password|passwd|api_key|apikey|credential|private|cookie|auth|^key$|_key$)",
    re.IGNORECASE,
)


def validate_rel_path(rel_path: str, repo_root: Path = REPO_ROOT) -> Path:
    raw = rel_path.replace("\\", "/").strip()
    if not raw or raw.startswith("/") or ".." in raw.split("/"):
        raise ValueError("invalid relative path")
    if not re.fullmatch(r"tools/[A-Za-z0-9._/-]+/config\.json", raw):
        raise ValueError("only tools/*/config.json targets are allowed")
    target = (repo_root / raw).resolve()
    tools_root = (repo_root / "tools").resolve()
    if tools_root not in target.parents:
        raise ValueError("path escapes tools/")
    return target


def validate_key_path(key: str) -> list[str]:
    parts = [p.strip() for p in key.split(".") if p.strip()]
    if not parts:
        raise ValueError("empty key")
    for part in parts:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", part):
            raise ValueError(f"invalid key segment: {part}")
        if BLOCKED_KEY_RE.search(part):
            raise ValueError(f"blocked sensitive key segment: {part}")
    return parts


def check_gitignored(rel_path: str, repo_root: Path = REPO_ROOT) -> bool:
    proc = subprocess.run(
        ["git", "check-ignore", "-q", rel_path],
        cwd=str(repo_root),
        check=False,
        capture_output=True,
    )
    return proc.returncode == 0


def parse_value(raw: str) -> Any:
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def set_nested_value(data: dict[str, Any], parts: list[str], value: Any) -> None:
    cur: dict[str, Any] = data
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    cur[parts[-1]] = value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Set non-secret key in gitignored tools/*/config.json")
    parser.add_argument("--path", required=True, help="Relative path like tools/cron-watch/config.json")
    parser.add_argument("--key", required=True, help="Dot-separated key like discord.channel_id")
    parser.add_argument("--value", required=True, help="JSON literal or plain string value")
    args = parser.parse_args(argv)

    try:
        target = validate_rel_path(args.path)
        rel_norm = target.relative_to(REPO_ROOT.resolve()).as_posix()
        parts = validate_key_path(args.key)
        if not check_gitignored(rel_norm):
            raise ValueError(f"target is not gitignored: {rel_norm}")

        if not target.exists():
            example = target.with_name("config.example.json")
            if example.exists():
                shutil.copyfile(example, target)
                created = True
            else:
                target.write_text("{}\n", encoding="utf-8")
                created = True
        else:
            created = False

        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("config root must be a JSON object")

        val = parse_value(args.value)
        set_nested_value(data, parts, val)

        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, target)

        print(
            json.dumps(
                {
                    "ok": True,
                    "path": rel_norm,
                    "key": ".".join(parts),
                    "created_from_example": created,
                },
                ensure_ascii=False,
            )
        )
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
