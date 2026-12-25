#!/usr/bin/env bash
# OpenCLI 설치 (웹사이트를 CLI로 다루는 도구, @jackwener/opencli)
# - npm으로 CLI를 사용자 범위에 설치하고 ~/.local/bin/opencli로 링크
# - AI 에이전트용 스킬(opencli-browser 등)도 npx skills로 전역 설치
# - 이미 설치돼 있으면 건너뜀
# - Node.js가 먼저 설치돼 있어야 함 (setup_nodejs)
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

cli_done=0
if command -v opencli >/dev/null 2>&1; then
    cli_done=1
fi
skill_done=0
if [[ -f "$HOME/.agents/skills/opencli-browser/SKILL.md" ]]; then
    skill_done=1
fi

if (( cli_done && skill_done )); then
    skip_done "OpenCLI is already installed ($(command -v opencli)) with skills"
fi

if (( ! cli_done )); then
    log_console 'setup_opencli' "Installing the OpenCLI (npm, latest)"
    npm_global_install @jackwener/opencli opencli
    opencli --version
fi

if (( ! skill_done )); then
    log_console 'setup_opencli' "Installing OpenCLI skills for AI agents"
    # npx skills 설치 도구는 익명 사용 데이터를 기본으로 보냄. 끄고 실행함
    export DISABLE_TELEMETRY=1
    export DO_NOT_TRACK=1
    PATH="$LOCAL_BIN:$PATH" npx --yes skills@latest add jackwener/opencli -g -a '*' -y || true
    if [[ ! -f "$HOME/.agents/skills/opencli-browser/SKILL.md" ]]; then
        log_console 'setup_opencli' "OpenCLI skills are not installed after running npx skills" >&2
        exit 1
    fi
    log_console 'setup_opencli' "OpenCLI skills installed"
fi
log_console 'setup_opencli' "OpenCLI setup done: run 'opencli' in a new terminal"
