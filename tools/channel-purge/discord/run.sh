#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
printf "Discord channel ID: "
read -r CHANNEL_ID
if [ -z "$CHANNEL_ID" ]; then
  echo "canceled: empty channel ID" >&2
  exit 1
fi
printf "Mode [dry-run / apply] (default dry-run): "
read -r MODE
if [ "$MODE" = "apply" ]; then
  exec python3 purge_channel.py --channel "$CHANNEL_ID" --apply
fi
exec python3 purge_channel.py --channel "$CHANNEL_ID"
