#!/usr/bin/env bash
# Freebuff CLI 설치 (npm, freebuff)
# - 사용자 Node.js(~/.local/node, setup_nodejs가 설치)에 전역 설치하고 ~/.local/bin/freebuff로 링크
# - 로그인은 설정하지 않음 (첫 실행 전에 freebuff login으로 로그인)
# - 이미 설치돼 있으면 건너뜀
# - Node.js가 먼저 설치돼 있어야 함 (setup_nodejs)
# Docs: https://docs.freebuff.page/cli/
# - 텔레메트리: 프롬프트·사용 데이터·광고 신호를 수집하고 공식 opt-out 설정이 없어 끌 수 없음
set -euo pipefail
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

source "$(dirname "$0")/lib.sh"

PATH="$LOCAL_BIN:$PATH"

if command -v freebuff >/dev/null 2>&1; then
    skip_done "Freebuff CLI is already installed ($(command -v freebuff))"
fi

log_console 'setup_freebuff_cli' "Installing the Freebuff CLI (npm, latest)"
npm_global_install freebuff@latest freebuff
freebuff --version
log_console 'setup_freebuff_cli' "Freebuff CLI setup done: run 'freebuff login' once, then 'freebuff' in a project folder"
