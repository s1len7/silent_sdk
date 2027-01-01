#!/bin/bash
# 사용률이 기준 미만으로 떨어지면 텔레그램으로 알린다 (Oracle 유휴 회수 방지 감시).
# 토큰과 채팅 ID는 Bitwarden(`TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID`) 우선, 폴백은 VM ~/.telegram-notify 파일(권한 600).
set -eu
SKIP_EXIT=3

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다.
# 라이브러리를 못 찾으면(파일만 복사해 배포·curl 실행 등) 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    # shellcheck source=/dev/null
    if ! source "$(dirname "${BASH_SOURCE[0]:-$0}")/../../../tools/silent-log/silent-log.sh" 2>/dev/null; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
fi

script="$HOME/low-usage-alert.sh"
wanted="$(cat <<'EOF'
#!/bin/bash
# CPU와 메모리 사용률이 둘 다 기준(기본 20%) 미만이면 하루 한 번 텔레그램으로 알린다.
set -u
THRESHOLD=${THRESHOLD:-20}
STATE=~/.low-usage-alert-state
# 로그 회전: silent-log 기준(1 MB × 3개 보관, 회전본 14일 삭제)과 같은 상한.
LOG=~/low-usage-alert.log
if [ -f "$LOG" ] && [ "$(wc -c < "$LOG" | tr -d ' ')" -ge 1000000 ]; then
  rm -f "$LOG.3"
  [ -f "$LOG.2" ] && mv -f "$LOG.2" "$LOG.3"
  [ -f "$LOG.1" ] && mv -f "$LOG.1" "$LOG.2"
  mv -f "$LOG" "$LOG.1"
fi
for i in 1 2 3; do
  [ -f "$LOG.$i" ] && find "$LOG.$i" -mtime +14 -exec rm -f {} \; 2>/dev/null
done
# CPU 사용률: /proc/stat 1초 간격 두 번 측정
read -r _ u1 n1 s1 i1 w1 q1 sq1 _ < /proc/stat
sleep 1
read -r _ u2 n2 s2 i2 w2 q2 sq2 _ < /proc/stat
total=$(( (u2+n2+s2+i2+w2+q2+sq2) - (u1+n1+s1+i1+w1+q1+sq1) ))
idle=$(( (i2+w2) - (i1+w1) ))
cpu=$(( total > 0 ? (total - idle) * 100 / total : 0 ))
mem=$(awk '/MemTotal/{t=$2} /MemAvailable/{a=$2} END{printf "%d", (t-a)*100/t}' /proc/meminfo)
echo "cpu=${cpu}% mem=${mem}% threshold=${THRESHOLD}%"
if [ "$cpu" -ge "$THRESHOLD" ] || [ "$mem" -ge "$THRESHOLD" ]; then
  rm -f "$STATE"
  exit 0
fi
today=$(date +%F)
if [ -f "$STATE" ] && [ "$(cat "$STATE")" = "$today" ]; then
  echo "already alerted today"
  exit 0
fi
if [ -f ~/silent_sdk/tools/silent-hub/agent-bridge/telegram/telegram_bridge.py ] && command -v python3 >/dev/null 2>&1; then
  msg="[silent-oracle-1] 사용률 낮음: CPU ${cpu}%, 메모리 ${mem}% (기준 ${THRESHOLD}% 미만). 유휴 회수 조건에 가까워질 수 있습니다."
  if python3 ~/silent_sdk/tools/silent-hub/agent-bridge/telegram/telegram_bridge.py --send "$msg" --env-file ~/.telegram-notify; then
    echo "$today" > "$STATE"
    exit 0
  fi
fi
if [ ! -f ~/.telegram-notify ]; then
  echo "no ~/.telegram-notify; alert skipped" >&2
  exit 0
fi
# shellcheck disable=SC1090
. ~/.telegram-notify
if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] || [ -z "${TELEGRAM_CHAT_ID:-}" ]; then
  echo "missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID in ~/.telegram-notify; alert skipped" >&2
  exit 0
fi
msg="[silent-oracle-1] 사용률 낮음: CPU ${cpu}%, 메모리 ${mem}% (기준 ${THRESHOLD}% 미만). 유휴 회수 조건에 가까워질 수 있습니다."
curl -s --max-time 30 -o /dev/null -w "telegram %{http_code}\n" \
  "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
  --data-urlencode "chat_id=${TELEGRAM_CHAT_ID}" \
  --data-urlencode "text=${msg}"
echo "$today" > "$STATE"
EOF
)"

script_ok=0
if [ -x "$script" ] && diff -q <(printf '%s\n' "$wanted") "$script" >/dev/null 2>&1; then
  script_ok=1
fi
cron_ok=0
if crontab -l 2>/dev/null | grep -q 'low-usage-alert.sh'; then
  cron_ok=1
fi

if [ "$script_ok" = 1 ] && [ "$cron_ok" = 1 ]; then
  log_console 'setup-low-usage-alert' "low usage alert is already installed, skipped"
  exit "$SKIP_EXIT"
fi

if [ "$script_ok" = 0 ]; then
  printf '%s\n' "$wanted" > "$script"
  chmod +x "$script"
  log_console 'setup-low-usage-alert' "installed: $script"
fi

# 1시간마다 실행하는 크론 등록 (이미 있으면 건너뜀)
if [ "$cron_ok" = 0 ]; then
  (crontab -l 2>/dev/null || true; echo '0 * * * * ~/low-usage-alert.sh >> ~/low-usage-alert.log 2>&1') | crontab -
  log_console 'setup-low-usage-alert' "cron registered: hourly"
else
  log_console 'setup-low-usage-alert' "cron already registered"
fi

~/low-usage-alert.sh
