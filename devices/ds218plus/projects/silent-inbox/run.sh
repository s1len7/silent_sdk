#!/bin/sh
# Muse secret chat + setup log receiver. Watchdog: restart on exit.
cd /volume1/homes/silent/silent-inbox || exit 1
if curl -s -m 3 http://127.0.0.1:6874/healthz >/dev/null 2>&1; then
  exit 0
fi
while true; do
  /usr/bin/python3 server.py >> server.log 2>&1
  sleep 5
done
