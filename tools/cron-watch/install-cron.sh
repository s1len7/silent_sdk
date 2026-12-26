#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCHEDULE="*/5 * * * *"
TAG="# silent-cron-watch"
CONFIG_PATH="${SCRIPT_DIR}/config.json"
LOG_PATH="${SCRIPT_DIR}/cron-watch.log"
MODE="install"

for arg in "$@"; do
  case "$arg" in
    --remove) MODE="remove" ;;
    --dry-run) MODE="dry-run" ;;
    *) echo "Usage: $0 [--remove | --dry-run]" >&2; exit 2 ;;
  esac
done

ENTRY="${SCHEDULE} cd '${SCRIPT_DIR}' && /usr/bin/env python3 '${SCRIPT_DIR}/watch.py' --config '${CONFIG_PATH}' >> '${LOG_PATH}' 2>&1 ${TAG}"

if [[ "$MODE" == "dry-run" ]]; then
  echo "$ENTRY"
  exit 0
fi

CURRENT="$(crontab -l 2>/dev/null || true)"
FILTERED="$(printf '%s\n' "$CURRENT" | grep -vF "$TAG" || true)"

if [[ "$MODE" == "remove" ]]; then
  printf '%s\n' "$FILTERED" | sed '/^$/N;/^\n$/D' | crontab -
  echo "Removed cron-watch entry."
  exit 0
fi

if [[ ! -f "$CONFIG_PATH" ]]; then
  echo "Missing ${CONFIG_PATH}. Copy config.example.json to config.json first." >&2
  exit 1
fi

{
  if [[ -n "$FILTERED" ]]; then
    printf '%s\n' "$FILTERED"
  fi
  printf '%s\n' "$ENTRY"
} | crontab -
echo "Installed cron-watch entry: ${SCHEDULE}"
