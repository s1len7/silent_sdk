#!/bin/bash
# 사용률이 기준 미만으로 떨어지면 텔레그램으로 알린다 (Oracle 유휴 회수 방지 감시).
# 토큰과 채팅 ID는 VM ~/.telegram-notify 파일(권한 600)에만 둔다. 형식: TOKEN=... / CHAT_ID=...
set -eu
cat > ~/low-usage-alert.sh <<'EOF'
#!/bin/bash
# CPU와 메모리 사용률이 둘 다 기준(기본 20%) 미만이면 하루 한 번 텔레그램으로 알린다.
set -u
THRESHOLD=${THRESHOLD:-20}
STATE=~/.low-usage-alert-state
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
if [ ! -f ~/.telegram-notify ]; then
  echo "no ~/.telegram-notify; alert skipped" >&2
  exit 0
fi
# shellcheck disable=SC1090
. ~/.telegram-notify
msg="[silent-oracle-1] 사용률 낮음: CPU ${cpu}%, 메모리 ${mem}% (기준 ${THRESHOLD}% 미만). 유휴 회수 조건에 가까워질 수 있습니다."
curl -s -o /dev/null -w "telegram %{http_code}\n" \
  "https://api.telegram.org/bot${TOKEN}/sendMessage" \
  --data-urlencode "chat_id=${CHAT_ID}" \
  --data-urlencode "text=${msg}"
echo "$today" > "$STATE"
EOF
chmod +x ~/low-usage-alert.sh
# 1시간마다 실행하는 크론 등록 (이미 있으면 건너뜀)
if crontab -l 2>/dev/null | grep -q 'low-usage-alert.sh'; then
  echo "cron already registered"
else
  (crontab -l 2>/dev/null; echo '0 * * * * ~/low-usage-alert.sh >> ~/low-usage-alert.log 2>&1') | crontab -
  echo "cron registered: hourly"
fi
~/low-usage-alert.sh
