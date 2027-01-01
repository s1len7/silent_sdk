#!/usr/bin/env bash
# DDNS 자동 갱신 설정: FreeDNS Direct URL을 10분마다 호출해
# 공인 IP가 바뀌어도 silent-oracle-1.mooo.com이 따라가게 한다.
# 토큰이 든 Direct URL은 ~/.freedns-update-url 파일(권한 600)에만 둔다.
# 파일이 없으면 안내만 하고 끝낸다. 값은 저장소에 넣지 않는다.
set -euo pipefail
SKIP_EXIT=3

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다.
# 라이브러리를 못 찾으면(파일만 복사해 배포·curl 실행 등) 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    # shellcheck source=/dev/null
    if ! source "$(dirname "${BASH_SOURCE[0]:-$0}")/../../../tools/silent-log/silent-log.sh" 2>/dev/null; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
fi

url_file="$HOME/.freedns-update-url"
script="$HOME/update-ddns.sh"

wanted="$(cat <<'EOS'
#!/usr/bin/env bash
# FreeDNS DDNS 갱신: 토큰 주소는 ~/.freedns-update-url 에만 있다
set -euo pipefail
url_file="$HOME/.freedns-update-url"
[ -f "$url_file" ] || exit 0
curl -fsS --max-time 30 "$(cat "$url_file")" >/dev/null
EOS
)"

script_ok=0
if [ -x "$script" ] && diff -q <(printf '%s\n' "$wanted") "$script" >/dev/null 2>&1; then
  script_ok=1
fi
cron_ok=0
if grep -qF "*/10 * * * * $script" <<< "$(crontab -l 2>/dev/null)"; then
  cron_ok=1
fi
# url_file은 사용자가 만드는 파일이다. 있으면 600인지도 확인한다.
url_ok=0
if [ -f "$url_file" ] && [ "$(stat -c '%a' "$url_file")" = "600" ]; then
  url_ok=1
fi

if [ "$script_ok" = 1 ] && [ "$cron_ok" = 1 ] && [ "$url_ok" = 1 ]; then
  log_console 'setup-ddns' "DDNS updater is already installed, skipped"
  exit "$SKIP_EXIT"
fi

if [ "$script_ok" = 0 ]; then
  printf '%s\n' "$wanted" > "$script"
  chmod +x "$script"
  log_console 'setup-ddns' "installed: $script"
fi

if [ "$cron_ok" = 0 ]; then
  (crontab -l 2>/dev/null || true; echo "*/10 * * * * $script") | crontab -
  log_console 'setup-ddns' "cron registered: every 10 minutes"
else
  log_console 'setup-ddns' "cron already registered, skip"
fi

if [ -f "$url_file" ]; then
  [ "$url_ok" = 1 ] || chmod 600 "$url_file"
  "$script" && log_console 'setup-ddns' "ddns update ok"
else
  log_console 'setup-ddns' "Direct URL file missing: create $url_file with the FreeDNS Direct URL, then chmod 600"
fi
