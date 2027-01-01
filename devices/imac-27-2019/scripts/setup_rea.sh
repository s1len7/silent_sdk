#!/usr/bin/env bash
# REA (Reverse Engineer Anything) 설치 (npm, rea-agents)
# - 사용자 Node.js(~/.local/node, setup_nodejs가 설치)에 전역 설치하고 ~/.local/bin/rea로 링크
# - rea setup으로 감지된 에이전트 전체에 MCP 서버와 번들 스킬을 등록
# - Hopper(네이티브 심층 분석)는 설치하지 않음 (JS/Electron·.NET 분석은 없이 동작)
# - Node.js가 먼저 설치돼 있어야 함 (setup_nodejs)
# Docs: https://github.com/morluto/rea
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

rea_json_has_entry() {
    [ -f "$1" ] && grep -Eq '"rea"[[:space:]]*:' "$1"
}

# rea setup이 등록한 MCP 항목이 해당 에이전트의 사용자 설정에 있는지 확인한다.
# 경로는 rea 문서(docs/getting-started/client-configuration.md)의 사용자 범위 기본 경로다.
rea_registered() {
    case "$1" in
        claude)
            rea_json_has_entry "${CLAUDE_CONFIG_DIR:-$HOME}/.claude.json"
            ;;
        codex)
            [ -f "$HOME/.codex/config.toml" ] && grep -Eq '^[[:space:]]*\[mcp_servers\.rea(\]|\.)' "$HOME/.codex/config.toml"
            ;;
        opencode)
            rea_json_has_entry "$HOME/.config/opencode/opencode.json" || rea_json_has_entry "$HOME/.config/opencode/opencode.jsonc"
            ;;
        kilo)
            local file
            for file in "$HOME/.config/kilo/config.json" "$HOME/.config/kilo/kilo.json" "$HOME/.config/kilo/kilo.jsonc" \
                "$HOME/.config/kilo/opencode.json" "$HOME/.config/kilo/opencode.jsonc"; do
                if rea_json_has_entry "$file"; then
                    return 0
                fi
            done
            return 1
            ;;
        gemini)
            rea_json_has_entry "${GEMINI_CLI_HOME:-$HOME}/.gemini/settings.json"
            ;;
        agy)
            rea_json_has_entry "$HOME/.gemini/config/mcp_config.json"
            ;;
        cursor)
            rea_json_has_entry "$HOME/.cursor/mcp.json"
            ;;
        copilot)
            rea_json_has_entry "${COPILOT_HOME:-$HOME/.copilot}/mcp-config.json"
            ;;
        *)
            return 0
            ;;
    esac
}

did_work=0
if ! command -v rea >/dev/null 2>&1; then
    log_console 'setup_rea' "Installing REA (npm, latest)"
    npm_global_install rea-agents@latest rea
    did_work=1
fi

rea --version

detected=""
missing=""
for exe in claude codex opencode kilo gemini agy cursor copilot; do
    if agent_exe_path "$exe" >/dev/null 2>&1; then
        detected="$detected $exe"
        if ! rea_registered "$exe"; then
            missing="$missing $exe"
        fi
    fi
done

if [ "$did_work" = 0 ] && [ -n "$detected" ] && [ -z "$missing" ]; then
    skip_done "REA is already installed and registered"
fi

# 감지된 에이전트 전체에 MCP 서버와 스킬 등록. 다시 실행해도 안전함 (기존 설정 백업)
rea setup --yes --all-detected
log_console 'setup_rea' "REA setup done: restart the agents to load the REA MCP server"
