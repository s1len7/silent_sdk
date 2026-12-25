#!/usr/bin/env bash
# setup_*.sh 모듈 공통 함수 (각 모듈에서 source해서 사용, setup_vm.sh가 모듈로 실행하지 않음)

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다.
# 라이브러리를 못 찾으면(파일만 복사해 배포·curl 실행 등) 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    # shellcheck source=/dev/null
    if ! source "$(dirname "${BASH_SOURCE[0]:-$0}")/../../../../../tools/silent-log/silent-log.sh" 2>/dev/null; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
fi

# 이미 설정돼 있을 때의 종료 코드 (setup_vm.sh가 SKIP으로 표시)
SKIP_EXIT=3

# 이미 설정돼 있다는 메시지를 출력하고 SKIP으로 종료
skip_done() {
    log_console 'lib' "$1, skipped"
    exit "$SKIP_EXIT"
}

# 인자로 받은 apt 패키지가 모두 설치돼 있으면 0
pkgs_installed() {
    local p
    for p in "$@"; do
        dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'install ok installed' || return 1
    done
}
