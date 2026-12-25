#!/bin/sh

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다 (bash 전용).
# sh로 실행되거나 라이브러리를 못 찾으면(컨테이너 단독 배포 등) 기존 echo와 같은 출력으로 계속한다.
if ! command -v log_console >/dev/null 2>&1; then
    if [ -n "${BASH_VERSION:-}" ]; then
        # shellcheck source=/dev/null
        . "$(dirname "$0")/../../../../../../tools/silent-log/silent-log.sh" 2>/dev/null || true
    fi
    command -v log_console >/dev/null 2>&1 || log_console() { printf '%s\n' "${2:-}"; }
fi

ADDON_FILE=ezville_wallpad.py

log_console 'run_addon' "[Info] run $ADDON_FILE ..."
python3 /srv/$ADDON_FILE "/data/options.json"
log_console 'run_addon' "[Info] unexpected exit!"
