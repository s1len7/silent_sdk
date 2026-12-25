#!/usr/bin/env bash
# Claude Code Setup 플러그인 설치 (anthropics/claude-plugins-official, Claude Code 전용)
# - 코드베이스를 분석해 훅·스킬·MCP 서버·서브에이전트·슬래시 명령 자동화를 추천하는 읽기 전용 스킬
# - 이미 설치돼 있으면 건너뜀
# Docs: https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-code-setup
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

plugin_id='claude-code-setup@claude-plugins-official'
marketplace='anthropics/claude-plugins-official'

claude_bin="$(agent_exe_path claude || true)"
if [[ -z "$claude_bin" ]]; then
    if [[ -d "$HOME/.claude" ]]; then
        log_console 'setup_claude_code_setup' "Warning: Claude Code config exists ($HOME/.claude) but the claude command was not found, registration skipped" >&2
        exit 1
    fi
    skip_done "Claude Code is not installed (no claude command)"
fi

plugin_installed() {
    "$claude_bin" plugin list 2>/dev/null | grep -Fq "$plugin_id"
}

if plugin_installed; then
    skip_done "Claude Code Setup plugin is already installed ($plugin_id)"
fi

log_console 'setup_claude_code_setup' "Installing the Claude Code Setup plugin ($plugin_id)"
"$claude_bin" plugin marketplace add "$marketplace"
# 비대화형 실행에서도 설치 확인에서 멈추지 않게 -y
"$claude_bin" plugin install "$plugin_id" -y
if ! plugin_installed; then
    log_console 'setup_claude_code_setup' "$plugin_id was not listed after installing it" >&2
    exit 1
fi
log_console 'setup_claude_code_setup' "Claude Code Setup plugin installed: $plugin_id"
echo "Ask Claude Code to recommend automations for a project"
