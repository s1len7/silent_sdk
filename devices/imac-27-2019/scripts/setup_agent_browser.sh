#!/usr/bin/env bash
# agent-browser 설치 (Vercel Labs의 브라우저 자동화 CLI, npm)
# - npm으로 CLI를 사용자 범위에 설치하고 ~/.local/bin/agent-browser로 링크
# - agent-browser install로 Chrome for Testing 다운로드 (이미 받았으면 건너뜀)
# - AI 에이전트용 스킬도 npx skills로 전역 설치하고, Claude Code는 플러그인으로 설치
# - 이미 설치돼 있으면 건너뜀
# - Node.js가 먼저 설치돼 있어야 함 (setup_nodejs)
# Docs: https://github.com/vercel-labs/agent-browser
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
export DISABLE_TELEMETRY=1

did_work=0

cli_done=0
if command -v agent-browser >/dev/null 2>&1; then
    cli_done=1
fi

if (( ! cli_done )); then
    log_console 'setup_agent_browser' "Installing agent-browser (npm, latest)"
    npm_global_install agent-browser@latest agent-browser
    did_work=1
fi
agent-browser --version

# Chrome for Testing 다운로드 (이미 받았으면 아무 일도 하지 않음)
agent-browser install

skill_done=0
if [[ -f "$HOME/.agents/skills/agent-browser/SKILL.md" ]]; then
    skill_done=1
fi
if (( ! skill_done )); then
    log_console 'setup_agent_browser' "Installing the agent-browser skill for AI agents"
    PATH="$LOCAL_BIN:$PATH" npx --yes skills@latest add vercel-labs/agent-browser -g -a '*' -y
    if [[ ! -f "$HOME/.agents/skills/agent-browser/SKILL.md" ]]; then
        log_console 'setup_agent_browser' "agent-browser skill is not installed after running npx skills" >&2
        exit 1
    fi
    did_work=1
fi

# Claude Code 플러그인 (agent-browser 저장소의 마켓플레이스)
claude_bin="$(agent_exe_path claude || true)"
if [[ -n "$claude_bin" || -d "$HOME/.claude" ]]; then
    if [[ -z "$claude_bin" ]]; then
        log_console 'setup_agent_browser' "Warning: Claude Code config exists ($HOME/.claude) but the claude command was not found, registration skipped" >&2
    elif "$claude_bin" plugin list --json 2>/dev/null | grep -q '"agent-browser@agent-browser"'; then
        log_console 'setup_agent_browser' "Claude Code: plugin agent-browser@agent-browser is already installed"
    else
        log_console 'setup_agent_browser' "Installing the Claude Code plugin agent-browser@agent-browser"
        "$claude_bin" plugin marketplace add vercel-labs/agent-browser
        # -y: 터미널 없이 실행될 때 설치 명령 선언 플러그인의 확인을 건너뜀
        "$claude_bin" plugin install agent-browser@agent-browser -y
        did_work=1
    fi
fi

if (( ! did_work )); then
    skip_done "agent-browser is already installed ($(command -v agent-browser)) with skills"
fi
log_console 'setup_agent_browser' "agent-browser setup done: run 'agent-browser' in a new terminal"
