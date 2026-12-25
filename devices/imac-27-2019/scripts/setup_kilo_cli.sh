#!/usr/bin/env bash
# Kilo Code CLI 설치 (npm, @kilocode/cli)
# - 사용자 Node.js(~/.local/node, setup_nodejs가 설치)에 전역 설치하고 ~/.local/bin/kilo로 링크
# - 로그인·API 키는 설정하지 않음 (첫 실행에서 /connect로 연결)
# - 이미 설치돼 있으면 설치는 건너뛰고 규칙 블록만 검사·갱신함
# - Node.js가 먼저 설치돼 있어야 함 (setup_nodejs)
# Docs: https://kilo.ai/docs/code-with-ai/platforms/cli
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
source "$(dirname "$0")/lib_agent_rules.sh"

PATH="$LOCAL_BIN:$PATH"

already_installed=0
if command -v kilo >/dev/null 2>&1; then
    already_installed=1
else
    log_console 'setup_kilo_cli' "Installing the Kilo Code CLI (npm, latest)"
    npm_global_install @kilocode/cli@latest kilo
    kilo --version
fi

# 텔레메트리: 제품 텔레메트리가 기본 켜짐. kilo.jsonc는 주석·대소문자 중복 키가 있을 수 있어
# jq로 다시 쓰면 내용이 사라질 수 있으므로 공식 환경 변수 KILO_TELEMETRY_LEVEL=off로 끔
set_shell_env KILO_TELEMETRY_LEVEL off
telemetry_changed=$shell_env_changed

# 설치가 끝난 뒤에만 규칙을 적용함 (설치 실패 시 규칙 파일만 남지 않게)
rules_status=0
agent_rules_apply kilo || rules_status=$?
if (( rules_status != 0 )); then
    log_console 'setup_kilo_cli' "Failed to apply the silent_sdk rules to Kilo Code CLI. See the message above" >&2
    exit 1
fi
if (( already_installed && agent_rules_changed == 0 && telemetry_changed == 0 )); then
    skip_done "Kilo Code CLI is already installed ($(command -v kilo)) and the rules are already applied"
fi
log_console 'setup_kilo_cli' "Kilo Code CLI setup done: run 'kilo' in a new terminal. Use /connect on first run"
