#!/bin/sh
# Muse secret chat + setup log receiver. Watchdog: restart on exit (bounded).
cd /volume1/homes/silent/silent-inbox || exit 1
if curl -s -m 3 http://127.0.0.1:6874/healthz >/dev/null 2>&1; then
  exit 0
fi

# server.log 회전: silent-log 기준(1 MB × 3개 보관, 회전본 14일 삭제)과 같은 상한.
log_file=server.log
rotate_log() {
  [ -f "$log_file" ] || return 0
  size=$(wc -c < "$log_file" 2>/dev/null | tr -d ' ')
  [ "${size:-0}" -ge 1000000 ] || return 0
  rm -f "$log_file.3"
  [ -f "$log_file.2" ] && mv -f "$log_file.2" "$log_file.3"
  [ -f "$log_file.1" ] && mv -f "$log_file.1" "$log_file.2"
  mv -f "$log_file" "$log_file.1"
}

prune_rotated() {
  for index in 1 2 3; do
    [ -f "$log_file.$index" ] || continue
    find "$log_file.$index" -mtime +14 -exec rm -f {} \; 2>/dev/null || true
  done
}

# 재시작 상한(§5): 1s → 5s → 30s 백오프로 최대 3회 재시작하고, 그래도 실패하면
# 자동 재시작을 멈추고 실패를 로그에 한 번 남긴다. 60초 이상 정상 동작하면 초기화한다.
attempt=1
while [ "$attempt" -le 4 ]; do
  rotate_log
  prune_rotated
  started=$(date +%s)
  /usr/bin/python3 server.py >> server.log 2>&1
  ran=$(( $(date +%s) - started ))
  if [ "$ran" -ge 60 ]; then
    attempt=1
  fi
  if [ "$attempt" -ge 4 ]; then
    break
  fi
  case "$attempt" in
    1) wait=1 ;;
    2) wait=5 ;;
    *) wait=30 ;;
  esac
  attempt=$((attempt + 1))
  sleep "$wait"
done
printf '%s [silent-inbox] watchdog stopped: server.py failed after 3 restarts\n' "$(date '+%Y-%m-%d %H:%M:%S')" >> server.log
exit 1
