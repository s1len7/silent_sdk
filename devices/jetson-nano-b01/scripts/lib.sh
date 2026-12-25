#!/usr/bin/env bash
# setup_*.sh 모듈 공통 함수 (각 모듈에서 source해서 사용, setup.sh가 모듈로 실행하지 않음)
# 공통 함수는 tools/silent-log/silent-log.sh가 원본이다. 못 찾으면 아래 폴백 정의로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    _silent_log="$(dirname "${BASH_SOURCE[0]:-}")/../../../tools/silent-log/silent-log.sh"
    if [[ -f "${BASH_SOURCE[0]:-}" && -f "$_silent_log" ]]; then
        # shellcheck source=/dev/null
        source "$_silent_log" 2>/dev/null || true
    fi
    unset _silent_log
    declare -F log_console >/dev/null 2>&1 || log_console() { printf '%s\n' "${2:-}"; }
fi

# silent-log.sh를 못 찾았을 때의 폴백 (원본과 같은 정의)
if ! declare -F skip_done >/dev/null 2>&1; then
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
fi
