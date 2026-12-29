#!/usr/bin/env bash
# 텔레그램 알림 전용 봇으로 메시지를 보낸다 (설치 없이 바로 실행).
# 설정: Bitwarden(TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID) 우선, 폴백은 같은 장비 폴더의 .env
# 송신 전용(--send): getUpdates 폴링은 silent-oracle-1 1곳에서만 실행한다 (중복 폴링 시 409 충돌).
# 사용법: notify_telegram.sh "<내용>" [에이전트] [호스트]
# 메시지 형식: [<호스트>][<에이전트>] <내용>, 4096자를 넘으면 자른다.
# 전송에 실패해도 경고만 남기고 종료 코드 0을 돌려준다 (알림이 작업을 막지 않게).
set -uo pipefail
# silent-log 공통 로그(log_console). 못 찾으면 기존 echo와 같은 출력으로 폴백해 셋업이 멈추지 않음
if ! declare -F log_console >/dev/null 2>&1; then
    _silent_log_src="${BASH_SOURCE[0]:-}"
    if [[ -n "$_silent_log_src" && -f "$(dirname "$_silent_log_src")/../../../tools/silent-log/silent-log.sh" ]]; then
        # shellcheck disable=SC1091
        source "$(dirname "$_silent_log_src")/../../../tools/silent-log/silent-log.sh" 2>/dev/null || true
    fi
    if ! declare -F log_console >/dev/null 2>&1; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
    unset _silent_log_src
fi


script_dir="$(cd "$(dirname "$0")" && pwd)"
device_dir="$(cd "$script_dir/.." && pwd)"
env_file="$device_dir/.env"

if [[ $# -lt 1 || -z "${1//[[:space:]]/}" ]]; then
    echo "Usage: $(basename "$0") <text> [agent] [host]" >&2
    exit 2
fi

text="$1"
agent="${2:-manual}"
if [[ -n "${3:-}" ]]; then
    host="$3"
elif command -v scutil >/dev/null 2>&1; then
    # macOS: 사용자가 붙인 컴퓨터 이름 (예: silent-imac)
    host="$(scutil --get ComputerName 2>/dev/null || hostname)"
else
    host="$(hostname)"
fi

bridge_script="$device_dir/../../tools/silent-tray/agent-bridge/telegram/telegram_bridge.py"
message="[$host][$agent] $text"
if (( ${#message} > 4096 )); then
    message="${message:0:4093}..."
fi

if [[ -f "$bridge_script" ]] && command -v python3 >/dev/null 2>&1; then
    if python3 "$bridge_script" --send "$message" --env-file "$env_file"; then
        log_console 'notify_telegram' "Notification sent"
        exit 0
    fi
    log_console 'notify_telegram' "Notification failed via telegram_bridge.py, skipped" >&2
    exit 0
fi

# .env에서 값을 읽는다 (마지막 줄을 쓰고, CR과 앞뒤 따옴표를 제거)
read_env() {
    sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" "$env_file" 2>/dev/null |
        tail -n 1 | tr -d '\r' |
        sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e "s/^[\"']//" -e "s/[\"']$//"
}

token="$(read_env TELEGRAM_BOT_TOKEN)"
chat_id="$(read_env TELEGRAM_CHAT_ID)"

if [[ -z "$token" || -z "$chat_id" ]]; then
    log_console 'notify_telegram' "TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is empty in $env_file, notification skipped" >&2
    exit 0
fi
if [[ ! "$chat_id" =~ ^-?[0-9]+$ ]]; then
    log_console 'notify_telegram' "TELEGRAM_CHAT_ID must be a number, notification skipped" >&2
    exit 0
fi

# JSON 문자열로 바꾼다: 역슬래시·큰따옴표를 이스케이프하고 줄바꿈은 \n으로 쓴다
escape_json() {
    sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' |
        awk 'BEGIN { ORS = "" } { gsub(/\r/, ""); if (NR > 1) printf "\\n"; print }'
}
escaped="$(printf '%s' "$message" | escape_json)"
payload="{\"chat_id\":\"$chat_id\",\"text\":\"$escaped\"}"

# 본문을 임시 파일로 넘긴다: Git Bash처럼 인자 인코딩이 UTF-8이 아닌 환경에서도
# 한글이 깨지지 않는다 (인자로 직접 넘기면 400 strings must be encoded in UTF-8).
payload_file="$(mktemp "${TMPDIR:-/tmp}/silent-notify.XXXXXX")" || exit 0
trap 'rm -f "$payload_file"' EXIT
printf '%s' "$payload" > "$payload_file"

response="$(curl -4 -sS -m 30 -X POST "https://api.telegram.org/bot${token}/sendMessage" \
    -H 'Content-Type: application/json; charset=utf-8' --data-binary @"$payload_file" 2>&1)"
curl_status=$?
if (( curl_status != 0 )); then
    log_console 'notify_telegram' "Notification failed: curl exit $curl_status" >&2
    exit 0
fi
if [[ "$response" != *'"ok":true'* ]]; then
    log_console 'notify_telegram' "Notification failed: $response" >&2
    exit 0
fi
log_console 'notify_telegram' "Notification sent"
