#!/usr/bin/env bash
# Chrome DevTools MCP를 설치된 AI 에이전트에 등록 (Claude Code, OpenCode, Codex, Gemini CLI, Kilo)
# - Claude Code: 공식 플러그인(chrome-devtools-mcp)으로 MCP와 스킬을 함께 설치
# - OpenCode·Codex·Gemini: 각 CLI의 mcp add로 등록
# - Kilo: mcp add가 대화형 입력만 받아서 ~/.config/kilo/kilo.jsonc의 mcp 키에 직접 추가
# - 이미 등록된 에이전트는 건너뛰고, 설치되지 않은 에이전트도 건너뜀
# - 서버가 직접 크롬을 띄우므로 npx와 Google Chrome이 필요 (setup_nodejs, Chrome은 수동 설치)
# - 텔레메트리: 사용 통계와 CrUX URL 조회가 기본 켜짐. 등록 인자(--no-usage-statistics,
#   --no-performance-crux)와 전역 설정(~/.config/cd4a/config.json)으로 끔.
#   전역 설정은 인자를 못 넘기는 Claude Code 플러그인 경로까지 적용됨
# Docs: https://github.com/ChromeDevTools/chrome-devtools-mcp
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
export DO_NOT_TRACK=1

server_name="chrome-devtools"
mcp_command=(npx -y chrome-devtools-mcp@latest --no-usage-statistics --no-performance-crux)
claude_plugin="chrome-devtools-mcp@chrome-devtools-plugins"
claude_marketplace="ChromeDevTools/chrome-devtools-mcp"
kilo_config="$HOME/.config/kilo/kilo.jsonc"

failures=""
did_work=0

# 전역 설정: 사용 통계와 CrUX 조회를 모든 실행 경로에서 끔
json_set_values "$HOME/.config/cd4a/config.json" '{"usageStatistics":false,"performanceCrux":false}'
if (( json_config_changed )); then
    did_work=1
fi

record_failure() {
    failures="${failures}$1"$'\n'
}

# mcp list 결과에 서버가 있는지 확인 (Gemini는 목록을 stderr로 내보내고, 연결 실패로 0이 아닌 코드로 끝날 수 있음)
mcp_listed() {
    local bin="$1" out
    out="$("$bin" mcp list 2>&1 || true)"
    printf '%s\n' "$out" | grep -Fq "$server_name"
}

# mcp add를 실행하고 mcp list에 서버가 보이는지 확인 (OpenCode·Codex·Gemini 공통)
register_mcp() {
    local label="$1" bin="$2"
    shift 2
    if mcp_listed "$bin"; then
        log_console 'setup_chrome_devtools_mcp' "$label: $server_name MCP is already registered"
        return 0
    fi
    if ! "$bin" "$@"; then
        record_failure "$label: failed to add the $server_name MCP server"
        return 1
    fi
    if ! mcp_listed "$bin"; then
        record_failure "$label: $server_name was not listed after adding it"
        return 1
    fi
    did_work=1
    log_console 'setup_chrome_devtools_mcp' "$label: registered the $server_name MCP server"
}

install_claude() {
    local bin ids
    if ! bin="$(agent_exe_path claude)"; then
        warn_agent_skipped "Claude Code" claude
        return 0
    fi
    ids="$("$bin" plugin list --json 2>/dev/null || true)"
    if printf '%s\n' "$ids" | jq -r '.[]?.id // empty' 2>/dev/null | grep -Fxq "$claude_plugin"; then
        log_console 'setup_chrome_devtools_mcp' "Claude Code: plugin $claude_plugin is already installed"
        return 0
    fi
    if ! "$bin" plugin marketplace add "$claude_marketplace"; then
        record_failure "Claude Code: failed to add marketplace $claude_marketplace"
        return 1
    fi
    # 비대화형 실행에서 설치 확인을 기다리지 않게 -y
    if ! "$bin" plugin install "$claude_plugin" -y; then
        record_failure "Claude Code: failed to install $claude_plugin"
        return 1
    fi
    did_work=1
    log_console 'setup_chrome_devtools_mcp' "Claude Code: installed plugin $claude_plugin"
}

install_opencode() {
    local bin
    if ! bin="$(agent_exe_path opencode)"; then
        warn_agent_skipped "OpenCode" opencode
        return 0
    fi
    # OpenCode는 --global 옵션이 없어 이름 뒤 --로 명령을 넘기면 전역 설정에 등록됨
    register_mcp OpenCode "$bin" mcp add "$server_name" -- "${mcp_command[@]}"
}

install_codex() {
    local bin
    if ! bin="$(agent_exe_path codex)"; then
        warn_agent_skipped "Codex CLI" codex
        return 0
    fi
    register_mcp Codex "$bin" mcp add "$server_name" -- "${mcp_command[@]}"
}

install_gemini() {
    local bin
    if ! bin="$(agent_exe_path gemini)"; then
        warn_agent_skipped "Gemini CLI" gemini
        return 0
    fi
    register_mcp "Gemini CLI" "$bin" mcp add -s user "$server_name" "${mcp_command[@]}"
}

# Kilo는 mcp add가 대화형이라 설정 파일의 mcp 키에 직접 추가
add_kilo_config() {
    local current new cmd_json tmp
    if [[ -s "$kilo_config" ]]; then
        if ! current="$(jq -e 'if type == "object" then . else error("not an object") end' "$kilo_config")"; then
            record_failure "Kilo: could not parse $kilo_config. Add the $server_name entry by hand"
            return 1
        fi
    else
        current='{"$schema":"https://app.kilo.ai/config.json"}'
    fi
    cmd_json="$(jq -n --args '$ARGS.positional' -- "${mcp_command[@]}")"
    if ! new="$(jq --arg name "$server_name" --argjson cmd "$cmd_json" '
        .mcp = ((.mcp // {}) | .[$name] = {type: "local", command: $cmd, enabled: true})
    ' <<<"$current")"; then
        record_failure "Kilo: could not update $kilo_config"
        return 1
    fi
    mkdir -p "$(dirname "$kilo_config")"
    if ! tmp="$(mktemp "$kilo_config.XXXXXX")"; then
        record_failure "Kilo: could not write $kilo_config"
        return 1
    fi
    if ! jq . <<<"$new" > "$tmp"; then
        rm -f "$tmp"
        record_failure "Kilo: could not write $kilo_config"
        return 1
    fi
    if ! mv "$tmp" "$kilo_config"; then
        rm -f "$tmp"
        record_failure "Kilo: could not replace $kilo_config"
        return 1
    fi
}

install_kilo() {
    local bin
    if ! bin="$(agent_exe_path kilo)"; then
        warn_agent_skipped "Kilo" kilo
        return 0
    fi
    if mcp_listed "$bin"; then
        log_console 'setup_chrome_devtools_mcp' "Kilo: $server_name MCP is already registered"
        return 0
    fi
    if ! add_kilo_config; then
        return 1
    fi
    if ! mcp_listed "$bin"; then
        record_failure "Kilo: $server_name was not listed after adding it"
        return 1
    fi
    did_work=1
    log_console 'setup_chrome_devtools_mcp' "Kilo: registered the $server_name MCP server"
}

if ! command -v npx >/dev/null 2>&1; then
    log_console 'setup_chrome_devtools_mcp' "npx not found. Run setup_nodejs.sh first" >&2
    exit 1
fi
if [[ ! -d "/Applications/Google Chrome.app" ]]; then
    log_console 'setup_chrome_devtools_mcp' "Google Chrome not found in /Applications. Install Chrome, then run this again" >&2
    exit 1
fi
if ! command -v jq >/dev/null 2>&1; then
    log_console 'setup_chrome_devtools_mcp' "jq not found. macOS 15 or later includes /usr/bin/jq" >&2
    exit 1
fi

install_claude || true
install_opencode || true
install_codex || true
install_gemini || true
install_kilo || true

if [[ -n "$failures" ]]; then
    log_console 'setup_chrome_devtools_mcp' "Agent MCP setup failed:" >&2
    printf '%s' "$failures" >&2
    exit 1
fi
if (( ! did_work )); then
    skip_done "Chrome DevTools MCP is already registered for the installed agents"
fi
log_console 'setup_chrome_devtools_mcp' "Agent MCP setup done"
