#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
printf "Tool name (blank = all): "
read -r TOOL_NAME
printf "Mode [dry-run / apply] (default dry-run): "
read -r MODE
if [ -z "$TOOL_NAME" ]; then
  if [ "$MODE" = "apply" ]; then
    exec python3 migrate.py --apply
  fi
  exec python3 migrate.py
fi
if [ "$MODE" = "apply" ]; then
  exec python3 migrate.py --tool "$TOOL_NAME" --apply
fi
exec python3 migrate.py --tool "$TOOL_NAME"
