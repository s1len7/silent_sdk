#!/usr/bin/env bash
# Playwright MCP를 설치된 AI 에이전트에 등록 (Claude Code, OpenCode, Codex, Gemini CLI, Kilo)
# - 접근성 스냅샷 기반 브라우저 자동화. 브라우저는 처음 쓸 때 자체 다운로드하므로 Chrome 설치 불필요
# - Claude Code·OpenCode·Codex·Gemini: 각 CLI의 mcp add로 사용자 범위에 등록
# - Kilo: mcp add가 대화형 입력만 받아서 ~/.config/kilo/kilo.jsonc의 mcp 키에 직접 추가
# - 이미 등록된 에이전트는 건너뛰고, 설치되지 않은 에이전트도 건너뜀
# - 서버는 npx -y @playwright/mcp@latest로 실행되므로 npx(Node.js)가 필요 (setup_nodejs)
# Docs: https://github.com/microsoft/playwright-mcp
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

server_name="playwright"
mcp_command=(npx -y @playwright/mcp@latest)
kilo_config="$HOME/.config/kilo/kilo.jsonc"

failures=""
did_work=0

record_failure() {
    failures="${failures}$1"$'\n'
}

# mcp list 결과에 서버가 있는지 확인 (Gemini는 목록을 stderr로 내보내고, 연결 실패로 0이 아닌 코드로 끝날 수 있음)
mcp_listed() {
    local bin="$1" config="${2:-}" out
    # OpenCode, Gemini CLI and Kilo list commands do not reliably show user-scope servers,
    # so their config file is checked when one is given
    if [[ -n "$config" ]]; then
        [[ -f "$config" ]] && grep -Fq "\"$server_name\"" "$config"
        return
    fi
    out="$("$bin" mcp list 2>&1 || true)"
    printf '%s\n' "$out" | grep -Fq "$server_name"
}

# mcp add를 실행하고 mcp list에 서버가 보이는지 확인 (OpenCode·Codex·Gemini 공통)
register_mcp() {
    local label="$1" bin="$2" config="${3:-}"
    shift 3
    if mcp_listed "$bin" "$config"; then
        log_console 'setup_playwright_mcp' "$label: $server_name MCP is already registered"
        return 0
    fi
    if ! "$bin" "$@"; then
        record_failure "$label: failed to add the $server_name MCP server"
        return 1
    fi
    if ! mcp_listed "$bin" "$config"; then
        record_failure "$label: $server_name was not listed after adding it"
        return 1
    fi
    did_work=1
    log_console 'setup_playwright_mcp' "$label: registered the $server_name MCP server"
}

install_claude() {
    local bin
    if ! bin="$(agent_exe_path claude)"; then
        warn_agent_skipped "Claude Code" claude
        return 0
    fi
    register_mcp "Claude Code" "$bin" "" mcp add -s user "$server_name" -- "${mcp_command[@]}"
}

install_opencode() {
    local bin
    if ! bin="$(agent_exe_path opencode)"; then
        warn_agent_skipped "OpenCode" opencode
        return 0
    fi
    # OpenCode는 --global 옵션이 없어 이름 뒤 --로 명령을 넘기면 전역 설정에 등록됨
    register_mcp OpenCode "$bin" "$HOME/.config/opencode/opencode.json" mcp add "$server_name" -- "${mcp_command[@]}"
}

install_codex() {
    local bin
    if ! bin="$(agent_exe_path codex)"; then
        warn_agent_skipped "Codex CLI" codex
        return 0
    fi
    register_mcp Codex "$bin" "" mcp add "$server_name" -- "${mcp_command[@]}"
}

install_gemini() {
    local bin
    if ! bin="$(agent_exe_path gemini)"; then
        warn_agent_skipped "Gemini CLI" gemini
        return 0
    fi
    register_mcp "Gemini CLI" "$bin" "$HOME/.gemini/settings.json" mcp add -s user "$server_name" "${mcp_command[@]}"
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
    if mcp_listed "$bin" "$kilo_config"; then
        log_console 'setup_playwright_mcp' "Kilo: $server_name MCP is already registered"
        return 0
    fi
    if ! add_kilo_config; then
        return 1
    fi
    if ! mcp_listed "$bin" "$kilo_config"; then
        record_failure "Kilo: $server_name was not listed after adding it"
        return 1
    fi
    did_work=1
    log_console 'setup_playwright_mcp' "Kilo: registered the $server_name MCP server"
}

if ! command -v npx >/dev/null 2>&1; then
    log_console 'setup_playwright_mcp' "npx not found. Run setup_nodejs.sh first" >&2
    exit 1
fi
if ! command -v jq >/dev/null 2>&1; then
    log_console 'setup_playwright_mcp' "jq not found. macOS 15 or later includes /usr/bin/jq" >&2
    exit 1
fi

install_claude || true
install_opencode || true
install_codex || true
install_gemini || true
install_kilo || true

if [[ -n "$failures" ]]; then
    log_console 'setup_playwright_mcp' "Agent MCP setup failed:" >&2
    printf '%s' "$failures" >&2
    exit 1
fi
if (( ! did_work )); then
    skip_done "Playwright MCP is already registered for the installed agents"
fi
log_console 'setup_playwright_mcp' "Agent MCP setup done"

