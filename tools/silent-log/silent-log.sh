#!/usr/bin/env bash
# setup_*.sh 모듈 공통 함수 (pi 계열 공용, 장비별 scripts/lib.sh가 source함)

# 이미 설정돼 있을 때의 종료 코드 (setup.sh가 SKIP으로 표시)
SKIP_EXIT=3

# 이미 설정돼 있다는 메시지를 출력하고 SKIP으로 종료
skip_done() {
    echo "$1, skipped"
    exit "$SKIP_EXIT"
}

# 인자로 받은 apt 패키지가 모두 설치돼 있으면 0
pkgs_installed() {
    local p
    for p in "$@"; do
        dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'install ok installed' || return 1
    done
}

# docker compose 파일의 서비스가 모두 실행 중이면 0
compose_running() {
    local file="$1" all running
    all="$(docker compose -f "$file" config --services 2>/dev/null | sort)"
    running="$(docker compose -f "$file" ps --services --status running 2>/dev/null | sort)"
    [[ -n "$all" && "$all" == "$running" ]]
}

# ---------------- 공용 로그 형식 함수 (logfmt) ----------------
# 설계: docs/architecture/setup-log-format.md
# 콘솔은 datetime > 앱 > 모듈 > 메시지, 파일 로그는 logfmt 원본 한 줄을 함께 남긴다.

# 앱 이름. 다른 프로그램에서 쓸 때는 환경변수로 바꿔 끼운다.
: "${SILENT_LOG_APP:=silent_sdk}"

# 콘솔용 시각. macOS 기본 date는 밀리초를 지원하지 않아 .000으로 채운다.
log_timestamp() {
    local ts
    ts="$(date '+%Y-%m-%d %H:%M:%S.%3N' 2>/dev/null)"
    case "$ts" in
        *N|'') ts="$(date '+%Y-%m-%d %H:%M:%S').000" ;;
    esac
    printf '%s' "$ts"
}

# 콘솔 한 줄: YYYY-MM-DD HH:MM:SS.mmm [<app>][<module>] <msg>
log_console() {
    local module="${1:-}" msg="${2:-}"
    module="$(printf '%s' "$module" | tr '\n\r' '  ')"
    msg="$(printf '%s' "$msg" | tr '\n\r' '  ' | tr -d '\000-\010\013\014\016-\037\177')"
    printf '%s [%s][%s] %s\n' "$(log_timestamp)" "${SILENT_LOG_APP:-silent_sdk}" "$module" "$msg"
}

# logfmt 값 이스케이프: 비었거나 공백·=·"·\·제어문자가 있으면 큰따옴표로 감싼다.
logfmt_escape() {
    local v="$1"
    # 탭·개행·CR 말고 다른 제어문자는 터미널 이스케이프 오염을 막기 위해 지운다.
    v="$(printf '%s' "$v" | tr -d '\000-\010\013\014\016-\037\177')"
    case "$v" in
        ''|*' '*|*$'\t'*|*$'\n'*|*$'\r'*|*'='*|*'"'*|*'\'*)
            v=${v//\\/\\\\}
            v=${v//\"/\\\"}
            v=${v//$'\n'/\\n}
            v=${v//$'\r'/\\r}
            v=${v//$'\t'/\\t}
            printf '"%s"' "$v"
            ;;
        *)
            printf '%s' "$v"
            ;;
    esac
}

# logfmt 한 줄: ts, level, msg, host 순서로 키=값, 뒤에 추가 키=값
# 예: ts=2026-12-22T09:00:00+09:00 level=info msg="Docker started" host=pi4-display module=setup_docker
logfmt() {
    local level="${1:-info}" msg="${2:-}"
    if (( $# >= 2 )); then shift 2; else shift $#; fi
    local ts; ts="$(date +%Y-%m-%dT%H:%M:%S%z 2>/dev/null || date +%Y-%m-%dT%H:%M:%S)"
    if (( ${#ts} > 19 )); then ts="${ts:0:22}:${ts:22:2}"; fi
    local host; host="$(hostname 2>/dev/null || echo unknown)"
    host="$(printf '%s' "$host" | tr '[:upper:]' '[:lower:]')"
    [[ -n "$host" ]] || host=unknown
    printf 'ts=%s level=%s msg=%s host=%s' "$ts" "$level" "$(logfmt_escape "$msg")" "$(logfmt_escape "$host")"
    local kv key
    for kv in "$@"; do
        # 키 형식이 아닌 인자는 파싱을 깨뜨리므로 버린다.
        case "$kv" in
            *=*)
                key="${kv%%=*}"
                case "$key" in
                    ''|*[!A-Za-z0-9_]*) continue ;;
                esac
                printf ' %s=%s' "$key" "$(logfmt_escape "${kv#*=}")"
                ;;
        esac
    done
    printf '\n'
}

# ---------------- 파일 로그 회전 ----------------
# 회전 상한은 silent_log.py의 MAX_LOG_BYTES·LOG_KEEP·LOG_KEEP_DAYS와 같은 기준이다.
# 파일당 1 MB에 닿으면 회전하고 회전본 3개를 유지하며 14일이 지난 회전본은 지운다.
: "${SILENT_LOG_MAX_BYTES:=1000000}"
: "${SILENT_LOG_KEEP:=3}"
: "${SILENT_LOG_KEEP_DAYS:=14}"

# 회전본(<path>.1 ~ <path>.<keep>) 중 보관 기간(기본 14일)이 지난 파일을 지운다.
log_prune_rotated() {
    local path="$1" keep="${2:-$SILENT_LOG_KEEP}" days="${3:-$SILENT_LOG_KEEP_DAYS}"
    (( days > 0 )) || return 0
    local index rotated
    for (( index = 1; index <= keep; index++ )); do
        rotated="$path.$index"
        [[ -e "$rotated" ]] || continue
        # -mmin +N은 N분을 넘긴 파일만 찾는다 (POSIX find, GNU·BSD 공통).
        find "$rotated" -mmin "+$(( days * 1440 ))" -exec rm -f -- {} + 2>/dev/null || true
    done
}

# 파일이 상한(1 MB)에 닿으면 회전한다: <path> → <path>.1, <path>.1 → .2 ... 최대 keep개 보관
log_rotate() {
    local path="$1" max="${2:-$SILENT_LOG_MAX_BYTES}" keep="${3:-$SILENT_LOG_KEEP}" days="${4:-$SILENT_LOG_KEEP_DAYS}"
    log_prune_rotated "$path" "$keep" "$days"
    [[ -f "$path" ]] || return 0
    local size
    size=$(wc -c < "$path" 2>/dev/null) || return 0
    (( size >= max )) || return 0
    local index
    for (( index = keep - 1; index >= 1; index-- )); do
        if [[ -e "$path.$index" ]]; then
            mv -f -- "$path.$index" "$path.$((index + 1))" || return 1
        fi
    done
    mv -f -- "$path" "$path.1"
}

# logfmt 한 줄을 파일에 덧붙인다. 폴더가 없으면 만들고, 상한을 넘으면 먼저 회전한다.
logfmt_file() {
    local path="${1:-${SILENT_LOG_FILE:-}}"
    if (( $# >= 1 )); then shift; fi
    [[ -n "$path" ]] || return 1
    local dir="${path%/*}"
    if [[ "$dir" != "$path" && -n "$dir" && ! -d "$dir" ]]; then
        mkdir -p -- "$dir"
    fi
    log_rotate "$path" || true
    logfmt "$@" >> "$path"
}

# 모듈 시작 첫 줄
log_step_start() {
    local name="$1"
    echo
    log_console "$name" "started"
    logfmt info "Step started" "module=$name"
}

# 모듈 종료 첫 줄: 결과·소요시간·사유
log_step_finish() {
    local name="${1:-}" result="${2:-}" seconds="${3:-0}" reason="${4:-}"
    local level=info
    [[ "$result" == FAIL* ]] && level=error
    if [[ -n "$reason" ]]; then
        log_console "$name" "$result (${seconds}s) - $reason"
    else
        log_console "$name" "$result (${seconds}s)"
    fi
    # "FAIL (exit 7)" 형태에서 종료 코드를 exit_code 필드로 분리한다.
    local exit_code=""
    case "$result" in
        *'(exit '*')')
            exit_code="${result##*'(exit '}"
            exit_code="${exit_code%%')'*}"
            ;;
    esac
    local fields=("module=$name" "result=${result%% *}" "seconds=$seconds")
    [[ -n "$exit_code" ]] && fields+=("exit_code=$exit_code")
    [[ -n "$reason" ]] && fields+=("reason=$reason")
    logfmt "$level" "Step finished" "${fields[@]}"
}

# 전체 셋업 요약 표 한 줄: 모듈명·결과·소요시간
log_summary_line() {
    local name="$1" result="$2" seconds="$3"
    printf '%-24s %s (%ss)\n' "$name" "$result" "$seconds"
}

# 전체 셋업 요약 로그(logfmt)
log_setup_summary() {
    local total="$1" skipped="$2" failed="$3" level=info
    local ok=$((total - skipped - failed))
    (( failed )) && level=error
    logfmt "$level" "Setup summary" "total=$total" "ok=$ok" "skipped=$skipped" "failed=$failed"
}
