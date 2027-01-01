#!/bin/bash
# silent-log-exception: CLI stdout output is the interface, not a log record
# Telegram bridge handler: forward message text (stdin) to a Reason Network
# agent and print its reply (stdout). Usage: handler.sh <reason-target>
# Example TELEGRAM_HANDLER_CMD:
#   /path/to/tools/silent-hub/agent-bridge/telegram/handler.sh <user>/<agent>
set -u
target="${1:-${TELEGRAM_REASON_TARGET:-}}"
if [ -z "$target" ]; then
  echo "handler.sh: reason target required (argument or TELEGRAM_REASON_TARGET)" >&2
  exit 2
fi
reason_bin="${REASON_BIN:-$HOME/.local/bin/reason}"
timeout="${TELEGRAM_HANDLER_TIMEOUT:-240}"
text=$(cat)
exec "$reason_bin" network "$target" "[telegram] $text" --timeout "$timeout"
