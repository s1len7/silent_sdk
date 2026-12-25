#!/usr/bin/env python3
# Claude Code PreToolUse guard: block or ask before dangerous shell commands
# and secret-file writes. Installed to ~/.claude/hooks/ by the claude
# settings setup steps; the source of truth is
# devices/_shared/hooks/claude-guard.py in silent_sdk.
# Exit 0 with no output lets the normal permission flow decide.
# A JSON deny/ask decision is printed for matched calls.
# Unreadable or unexpected input exits 2 (block) so a broken guard fails
# closed instead of waving the call through.

import json
import os
import re
import sys

# silent_log.py 복사본이 같은 폴더에 없으면 기존 print 출력으로 계속한다.
try:
    import silent_log
    silent_log.configure(module="claude-guard", file="")
except ImportError:
    silent_log = None


def log(level, msg):
    if silent_log is not None:
        silent_log.log(level, msg)
    else:
        print(msg, file=sys.stderr)

# Recursive force delete aimed at a root, home or wildcard itself.
# Subpaths such as /tmp/x or ~/Documents are ask, not deny.
RM_DENY = re.compile(
    r"\brm\s+(?:-[a-z]+\s+|--[a-z-]+\s+)*"
    r"(?:--\s+)?[\"']?(/|~|\$HOME|\$\{HOME\}|\*|\.)[\"']?(?:\s|;|&|\||$)",
    re.IGNORECASE,
)
RM_RECURSIVE = re.compile(
    r"\brm\s+(?:-[a-z]*r[a-z]*\b|--recursive\b)", re.IGNORECASE
)
REMOVE_ITEM = re.compile(
    r"\b(?:Remove-Item|ri)\b(?=[^;|]*-Recurse\b)(?=[^;|]*-Force\b)"
    r"[^;|]*?(?:-Path\s+)?[\"']?([A-Za-z]:\\?|~|\$HOME|\$env:USERPROFILE|\*)"
    r"[\"']?(?:\s|;|&|\||$)",
    re.IGNORECASE,
)
REMOVE_ITEM_RECURSIVE = re.compile(
    r"\b(?:Remove-Item\b[^;|]*-Recurse\b|ri\s+-[a-z]*r[a-z]*\b)", re.IGNORECASE
)

DENY = [
    (RM_DENY, "Recursive force delete of a root, home or wildcard path is blocked."),
    (REMOVE_ITEM,
     "Recursive force delete of a drive root, home or wildcard path is blocked."),
    (re.compile(r"\bgit\s+push\b[^;|]*(?:--force(?!-with-lease|-if-includes)|\s-f\b|\s\+[^\s:]+)",
                re.IGNORECASE),
     "Force push is blocked. Use --force-with-lease if a rewrite is intended."),
    (re.compile(r"\b(?:mkfs|diskpart|format\s+[A-Za-z]:)", re.IGNORECASE),
     "Disk formatting or partitioning is blocked."),
    (re.compile(r"\bdd\b[^;|]*\bof=/dev/(?!null\b|zero\b|stdout\b|stderr\b)",
                re.IGNORECASE),
     "Writing directly to a device with dd is blocked."),
]

ASK = [
    (RM_RECURSIVE, "Recursive delete: confirm the target path first."),
    (REMOVE_ITEM_RECURSIVE, "Recursive delete: confirm the target path first."),
    (re.compile(r"\b(?:rd|rmdir)\s+/s\b", re.IGNORECASE),
     "Recursive delete: confirm the target path first."),
    (re.compile(r"\bdel\s+/s\b", re.IGNORECASE),
     "Recursive delete: confirm the target path first."),
    (re.compile(r"\bgit\s+reset\s+--hard\b", re.IGNORECASE),
     "git reset --hard discards local changes: confirm first."),
    (re.compile(r"\bgit\s+clean\s+-[a-z]*f", re.IGNORECASE),
     "git clean -f deletes untracked files: confirm first."),
    (re.compile(r"\bgit\s+push\b[^;|]*--force-with-lease", re.IGNORECASE),
     "Force push with lease rewrites remote history: confirm first."),
]

SECRET_FILE = re.compile(
    r"^(\.env(\..+)?|.*\.(pem|key|pfx|p12)|credentials.*|.*secret.*)$",
    re.IGNORECASE,
)


def decide_command(command):
    # A command that only mentions a pattern (echo, grep) is not running it
    first = command.strip().split(None, 1)[0].lower() if command.strip() else ""
    if first in ("echo", "printf", "grep", "rg", "select-string"):
        return None, None
    for pattern, reason in DENY:
        if pattern.search(command):
            return "deny", reason
    for pattern, reason in ASK:
        if pattern.search(command):
            return "ask", reason
    return None, None


def decide_write(file_path):
    name = os.path.basename(file_path.replace("\\", "/"))
    if name == ".env.example" or name.endswith(".example"):
        return None, None
    if SECRET_FILE.match(name):
        return "ask", f"Writing a secret-looking file ({name}): confirm first."
    return None, None


def main():
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise ValueError("hook input is not an object")
        tool = data.get("tool_name", "")
        tool_input = data.get("tool_input") or {}
        if not isinstance(tool_input, dict):
            raise ValueError("tool_input is not an object")
    except Exception as error:
        log("error", f"claude-guard: unreadable hook input: {error}")
        return 2
    if tool in ("Bash", "PowerShell"):
        command = tool_input.get("command", "")
        if not isinstance(command, str) or not command.strip():
            return 0
        decision, reason = decide_command(command)
    elif tool in ("Write", "Edit", "MultiEdit"):
        file_path = tool_input.get("file_path", "")
        if not isinstance(file_path, str) or not file_path.strip():
            return 0
        decision, reason = decide_write(file_path)
    else:
        return 0
    if decision is None:
        return 0
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
