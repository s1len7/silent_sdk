#!/usr/bin/env bash
# Claude Code Setup 플러그인 설치 (anthropics/claude-plugins-official, Claude Code 전용)
# - 코드베이스를 분석해 훅·스킬·MCP 서버·서브에이전트·슬래시 명령 자동화를 추천하는 읽기 전용 스킬
# - 이미 설치돼 있으면 건너뜀
# Docs: https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-code-setup
set -euo pipefail
source "$(dirname "$0")/lib.sh"

plugin_id='claude-code-setup@claude-plugins-official'
marketplace='anthropics/claude-plugins-official'

if [[ ! -d "$HOME/.claude" ]]; then
    skip_done "Claude Code is not installed ($HOME/.claude not found)"
fi

claude_bin="$(command -v claude || true)"
if [[ -z "$claude_bin" && -x "$HOME/.local/bin/claude" ]]; then
    claude_bin="$HOME/.local/bin/claude"
fi
if [[ -z "$claude_bin" ]]; then
    echo "claude command not found. Run setup_claude_code first" >&2
    exit 1
fi

plugin_installed() {
    "$claude_bin" plugin list 2>/dev/null | grep -Fq "$plugin_id"
}

if plugin_installed; then
    skip_done "Claude Code Setup plugin is already installed ($plugin_id)"
fi

echo "Installing the Claude Code Setup plugin ($plugin_id)"
"$claude_bin" plugin marketplace add "$marketplace"
# 비대화형 실행에서도 설치 확인에서 멈추지 않게 -y
"$claude_bin" plugin install "$plugin_id" -y
if ! plugin_installed; then
    echo "$plugin_id was not listed after installing it" >&2
    exit 1
fi
echo "Claude Code Setup plugin installed: $plugin_id"
echo "Ask Claude Code to recommend automations for a project"
