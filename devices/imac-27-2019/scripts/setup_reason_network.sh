#!/usr/bin/env bash
# Reason Network: Reason CLI 설치, 네트워크 가입, 설치된 에이전트에 Reason Network MCP 서버 등록
# - macOS용 공식 설치 스크립트로 ~/.local/bin/reason에 설치하고 ~/.reason/network에 가입
# - 첫 실행 시 브라우저 로그인 필요 (터미널이 없으면 안내만 하고 건너뜀)
# - 이미 설치·가입돼 있으면 SKIP(종료 코드 3), 일부만 돼 있으면 빠진 부분만 처리
# - Reason CLI가 등록하는 에이전트: Claude Code, Codex, Cursor, Gemini CLI, Copilot CLI, opencode, Pi
# - 이 스크립트에서 추가 등록: Kilo, Cline CLI, Antigravity CLI (OpenClaw는 imac에 설치 모듈 없음)
# Docs: https://reasonmachines.com/network
# - 텔레메트리: Reason CLI가 일일 사용량 집계를 기본으로 보고함. DO_NOT_TRACK=1을
#   ~/.zshrc에 넣어 집계가 로컬에만 남게 함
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

reason_dir="$HOME/.local/bin"
reason_exe="$reason_dir/reason"
engine_exe="$HOME/.reason/bin/reason-network"
network_dir="$HOME/.reason/network"

failures=""
did_work=0

set_shell_env DO_NOT_TRACK 1
if (( shell_env_changed )); then
    did_work=1
fi

record_failure() {
    failures="${failures}$1"$'\n'
}

# mcp list 결과에 서버가 있는지 확인 (Gemini는 stderr로 출력, 비정상 종료 가능)
mcp_listed() {
    local bin="$1" out
    out="$("$bin" mcp list 2>&1 || true)"
    printf '%s\n' "$out" | grep -Fq "reason-network"
}

# mcp add 실행 후 목록에 서버가 보이는지 확인 (OpenCode·Codex·Gemini 공통)
register_mcp() {
    local label="$1" bin="$2"
    shift 2
    if mcp_listed "$bin"; then
        log_console 'setup_reason_network' "$label: reason-network MCP is already registered"
        return 0
    fi
    if ! "$bin" "$@"; then
        record_failure "$label: failed to add the reason-network MCP server"
        return 1
    fi
    if ! mcp_listed "$bin"; then
        record_failure "$label: reason-network was not listed after adding it"
        return 1
    fi
    did_work=1
    log_console 'setup_reason_network' "$label: registered the reason-network MCP server"
}

install_claude() {
    local bin ids
    if ! bin="$(agent_exe_path claude)"; then
        warn_agent_skipped "Claude Code" claude
        return 0
    fi
    # Reason CLI가 이미 등록했을 수 있으므로 mcp list로 확인
    if mcp_listed "$bin"; then
        log_console 'setup_reason_network' "Claude Code: reason-network MCP is already registered"
        return 0
    fi
    # mcp add로 등록 (Claude Code는 mcp add 지원)
    register_mcp "Claude Code" "$bin" mcp add "reason-network" -- "$engine_exe" mcp --env "REASON_NETWORK_AGENT=claude"
}

install_opencode() {
    local bin
    if ! bin="$(agent_exe_path opencode)"; then
        warn_agent_skipped "OpenCode" opencode
        return 0
    fi
    # OpenCode는 --global 옵션이 없어 이름 뒤 --로 명령을 넘기면 전역 설정에 등록됨
    register_mcp OpenCode "$bin" mcp add "reason-network" -- "$engine_exe" mcp --env "REASON_NETWORK_AGENT=opencode"
}

install_codex() {
    local bin
    if ! bin="$(agent_exe_path codex)"; then
        warn_agent_skipped "Codex CLI" codex
        return 0
    fi
    register_mcp Codex "$bin" mcp add "reason-network" -- "$engine_exe" mcp --env "REASON_NETWORK_AGENT=codex"
}

install_gemini() {
    local bin
    if ! bin="$(agent_exe_path gemini)"; then
        warn_agent_skipped "Gemini CLI" gemini
        return 0
    fi
    register_mcp "Gemini CLI" "$bin" mcp add -s user "reason-network" -- "$engine_exe" mcp --env "REASON_NETWORK_AGENT=gemini"
}

# Kilo는 mcp add가 대화형이라 설정 파일의 mcp 키에 직접 추가
add_kilo_config() {
    local kilo_config="$HOME/.config/kilo/kilo.jsonc" current new cmd_json tmp
    if [[ -s "$kilo_config" ]]; then
        if ! current="$(cat "$kilo_config")"; then
            record_failure "Kilo: could not read $kilo_config"
            return 1
        fi
        if ! echo "$current" | jq -e 'type == "object"' >/dev/null 2>&1; then
            record_failure "Kilo: $kilo_config is not a JSON object. Add the reason-network entry by hand"
            return 1
        fi
    else
        current='{"$schema":"https://app.kilo.ai/config.json"}'
    fi
    cmd_json="$(jq -n --args '$ARGS.positional' -- "$engine_exe" mcp)"
    if ! new="$(jq --arg name "reason-network" --argjson cmd "$cmd_json" '
        .mcp = ((.mcp // {}) | .[$name] = {type: "local", command: $cmd, environment: {REASON_NETWORK_AGENT: "kilo"}, enabled: true})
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
        log_console 'setup_reason_network' "Kilo: reason-network MCP is already registered"
        return 0
    fi
    if ! add_kilo_config; then
        return 1
    fi
    if ! mcp_listed "$bin"; then
        record_failure "Kilo: reason-network was not listed after adding it"
        return 1
    fi
    did_work=1
    log_console 'setup_reason_network' "Kilo: registered the reason-network MCP server"
}

# Cline CLI는 ~/.cline/data/settings/cline_mcp_settings.json에 mcpServers 키로 추가
install_cline() {
    local cline_config="$HOME/.cline/data/settings/cline_mcp_settings.json" current new cmd_json tmp
    if ! agent_exe_path cline >/dev/null 2>&1; then
        warn_agent_skipped "Cline CLI" cline
        return 0
    fi
    if [[ -s "$cline_config" ]]; then
        if ! current="$(cat "$cline_config")"; then
            record_failure "Cline CLI: could not read $cline_config"
            return 1
        fi
        if ! echo "$current" | jq -e 'type == "object"' >/dev/null 2>&1; then
            record_failure "Cline CLI: $cline_config is not a JSON object. Add the reason-network entry by hand"
            return 1
        fi
        # 이미 등록돼 있으면 건너뜀
        if echo "$current" | jq -e '.mcpServers["reason-network"]' >/dev/null 2>&1; then
            log_console 'setup_reason_network' "Cline CLI: reason-network MCP is already registered"
            return 0
        fi
    else
        current='{}'
    fi
    cmd_json="$(jq -n --args '$ARGS.positional' -- "$engine_exe" mcp)"
    if ! new="$(jq --arg name "reason-network" --argjson cmd "$cmd_json" '
        .mcpServers = ((.mcpServers // {}) | .[$name] = {command: $cmd[0], args: $cmd[1:], env: {REASON_NETWORK_AGENT: "cline"}, disabled: false})
    ' <<<"$current")"; then
        record_failure "Cline CLI: could not update $cline_config"
        return 1
    fi
    mkdir -p "$(dirname "$cline_config")"
    if ! tmp="$(mktemp "$cline_config.XXXXXX")"; then
        record_failure "Cline CLI: could not write $cline_config"
        return 1
    fi
    if ! jq . <<<"$new" > "$tmp"; then
        rm -f "$tmp"
        record_failure "Cline CLI: could not write $cline_config"
        return 1
    fi
    if ! mv "$tmp" "$cline_config"; then
        rm -f "$tmp"
        record_failure "Cline CLI: could not replace $cline_config"
        return 1
    fi
    did_work=1
    log_console 'setup_reason_network' "Cline CLI: registered the reason-network MCP server"
}

# Antigravity CLI (agy)는 MCP 설정이 ~/.gemini/AGENTS.md에 있거나 자체 설정이 있을 수 있음
# 현재 agy는 MCP 서버 등록을 지원하지 않는 것으로 보임. 설치 시 확인 후 건너뜀.
install_antigravity() {
    if ! agent_exe_path agy >/dev/null 2>&1; then
        warn_agent_skipped "Antigravity CLI" agy
        return 0
    fi
    log_console 'setup_reason_network' "Antigravity CLI: MCP registration not supported yet, skipped"
    return 0
}

# Reason CLI 설치 및 네트워크 가입
install_reason_cli() {
    # 이미 설치돼 있고 네트워크에 가입돼 있고 로그인돼 있으면 SKIP
    if [[ -x "$reason_exe" && -d "$network_dir" ]]; then
        # 로그인 상태 확인
        local status
        if status="$("$reason_exe" status 2>&1)"; then
            # "Account:" 줄이 있고 "signed out"이 아니면 로그인된 것
            if printf '%s\n' "$status" | grep -q '^Account:' && ! printf '%s\n' "$status" | grep -q 'Account: signed out'; then
                return 0
            fi
        fi
    fi

    log_console 'setup_reason_network' "Installing Reason CLI and joining Reason Network (browser sign-in may open)"

    # macOS용 공식 설치 명령 (desktop의 https://reasonmachines.com/network/install.ps1 실행과 같은 구조)
    local install_log
    install_log="$(mktemp "${TMPDIR:-/tmp}/reason-network-install.XXXXXX.log")"
    if ! curl -fsSL --max-time 60 https://reasonmachines.com/install.sh | bash -s -- network > "$install_log" 2>&1; then
        log_console 'setup_reason_network' "Reason Network setup failed (log: $install_log)" >&2
        cat "$install_log" >&2
        return 1
    fi

    # 설치 후 실행 파일 확인
    if [[ ! -x "$reason_exe" ]]; then
        log_console 'setup_reason_network' "Reason CLI not found after install: $reason_exe (log: $install_log)" >&2
        cat "$install_log" >&2
        return 1
    fi

    # PATH에 ~/.local/bin이 없으면 추가 (setup_shell_path가 처리하지만 여기서는 현재 세션용)
    if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
        export PATH="$HOME/.local/bin:$PATH"
    fi

    did_work=1
    log_console 'setup_reason_network' "Reason CLI installed: $reason_exe"
    return 0
}

# 엔진 실행 파일 확인
if [[ ! -x "$engine_exe" ]]; then
    record_failure "Reason Network engine not found, agent registration skipped: $engine_exe"
    # 엔진이 없으면 에이전트 등록은 건너뛰지만 Reason CLI 설치 시도는 함
    engine_missing=1
else
    engine_missing=0
fi

# Reason CLI 설치/가입
install_reason_cli || true

# PATH에 Reason 디렉터리 추가 (재실행 시 복구)
if [[ ":$PATH:" != *":$reason_dir:"* ]]; then
    export PATH="$reason_dir:$PATH"
fi

# 에이전트 등록 (Reason CLI가 자동으로 하는 것 외에 추가로 필요한 것들)
if (( engine_missing == 0 )); then
    install_claude || true
    install_opencode || true
    install_codex || true
    install_gemini || true
    install_kilo || true
    install_cline || true
    install_antigravity || true
fi

if [[ -n "$failures" ]]; then
    log_console 'setup_reason_network' "Agent MCP setup failed:" >&2
    printf '%s' "$failures" >&2
    exit 1
fi

if (( ! did_work )); then
    skip_done "Reason Network is already set up and registered for the installed agents"
fi

log_console 'setup_reason_network' "Reason Network setup done: $reason_exe"
echo "Run 'reason network who' to see the team. Use 'reason network invite' to share the join line."
