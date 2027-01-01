#!/usr/bin/env bash
# OpenCode v2 CLI 설치 (공식 설치 스크립트, ~/.opencode/bin)
# PATH는 스크립트가 임의로 바꾸지 않고, 필요하면 추가할 줄을 안내만 함
set -euo pipefail

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다.
# 라이브러리를 못 찾으면(파일만 복사해 배포·curl 실행 등) 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    # shellcheck source=/dev/null
    if ! source "$(dirname "${BASH_SOURCE[0]:-$0}")/../../../tools/silent-log/silent-log.sh" 2>/dev/null; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
fi

source "$(dirname "$0")/lib.sh"

opencode_bin="$HOME/.opencode/bin/opencode"

# v2가 설치돼 있으면 건너뜀 (v1은 v2로 교체)
if [[ -x "$opencode_bin" ]] && [[ "$("$opencode_bin" --version 2>/dev/null)" == *v2.* ]]; then
    if command -v opencode >/dev/null 2>&1; then
        skip_done "OpenCode v2 is already available ($("$opencode_bin" --version))"
    fi
    log_console 'setup_opencode' "OpenCode v2 is installed at $opencode_bin, but not on PATH"
    echo "Add this line to ~/.profile, then log in again:"
    echo "  export PATH=\"$HOME/.opencode/bin:\$PATH\""
    exit 0
fi

log_console 'setup_opencode' "Installing OpenCode v2 (official install script)"
curl -fsSL --max-time 60 https://opencode.ai/v2/install | bash

if [[ ! -x "$opencode_bin" ]]; then
    log_console 'setup_opencode' "opencode not found after install: $opencode_bin" >&2
    exit 1
fi
log_console 'setup_opencode' "OpenCode $("$opencode_bin" --version) installed at $opencode_bin"
if [[ ":$PATH:" == *":$HOME/.opencode/bin:"* ]]; then
    log_console 'setup_opencode' "OpenCode setup done: run 'opencode' in a new terminal"
else
    echo "Add this line to ~/.profile, then log in again:"
    echo "  export PATH=\"$HOME/.opencode/bin:\$PATH\""
fi
