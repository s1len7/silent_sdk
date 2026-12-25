#!/usr/bin/env bash
# Ponytail 스킬·플러그인 설치 (Claude Code, OpenCode, Kilo)
# - Claude Code: 공식 마켓플레이스에서 ponytail 설치
# - OpenCode·Kilo: ponytail 플러그인 설치
# - 설치는 사용자 범위로 하고, 이미 있는 항목은 건너뛰고 빠진 항목만 처리
# - jq는 macOS 15부터 기본 포함 (/usr/bin/jq)
# Docs: https://github.com/DietrichGebert/ponytail
#       https://github.com/DietrichGebert/ponytail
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

opencode_config="$HOME/.config/opencode/opencode.json"
opencode_configc="$HOME/.config/opencode/opencode.jsonc"
kilo_configs=(
    "$HOME/.config/kilo/kilo.jsonc"
    "$HOME/.config/kilo/kilo.json"
    "$HOME/.config/kilo/opencode.json"
    "$HOME/.config/kilo/opencode.jsonc"
    "$HOME/.config/kilo/tui.json"
    "$HOME/.config/kilo/tui.jsonc"
)

failures=""
did_work=0
npx_state=""

record_failure() {
    failures="${failures}$1"$'\n'
}

claude_plugin_ids() {
    local out
    if ! out="$("$claude_bin" plugin list --json 2>/dev/null)"; then
        log_console 'setup_ponytail' "claude plugin list --json failed" >&2
        return 2
    fi
    [[ -n "$out" ]] || return 0
    if ! printf '%s\n' "$out" | jq -r '.[]? | .id // empty'; then
        log_console 'setup_ponytail' "Could not parse claude plugin list --json" >&2
        return 2
    fi
}

claude_plugin_installed() {
    local id="$1" ids
    if ! ids="$(claude_plugin_ids)"; then
        return 2
    fi
    printf '%s\n' "$ids" | grep -Fxq "$id"
}

install_claude_plugin() {
    local id="$1" marketplace="$2" status
    if claude_plugin_installed "$id"; then
        log_console 'setup_ponytail' "Claude Code: plugin $id is already installed"
        return 0
    else
        status=$?
    fi
    if (( status == 2 )); then
        record_failure "Claude Code: could not list installed plugins"
        return 1
    fi
    if ! "$claude_bin" plugin marketplace add "$marketplace"; then
        record_failure "Claude Code: failed to add marketplace $marketplace"
        return 1
    fi
    # 비대화형 실행에서 설치 명령이 뜨면 자동 수락
    if ! "$claude_bin" plugin install "$id" -y; then
        record_failure "Claude Code: failed to install $id"
        return 1
    fi
    if ! claude_plugin_installed "$id"; then
        record_failure "Claude Code: $id was not listed after install"
        return 1
    fi
    did_work=1
    log_console 'setup_ponytail' "Claude Code: installed plugin $id"
}

opencode_has_plugin() {
    local needle="$1" file
    for file in "$opencode_config" "$opencode_configc"; do
        [[ -f "$file" ]] || continue
        if grep -Fq "$needle" "$file"; then
            return 0
        fi
    done
    return 1
}

# OpenCode V1은 plugin add 명령이 없어 설정 파일에 직접 추가
add_opencode_v1_plugin() {
    local entry="$1" current new tmp
    if [[ -s "$opencode_config" ]]; then
        if ! current="$(jq -e 'if type == "object" then . else error("not an object") end' "$opencode_config")"; then
            log_console 'setup_ponytail' "Invalid JSON in $opencode_config, fix or remove it" >&2
            return 1
        fi
    else
        current='{"$schema":"https://opencode.ai/config.json"}'
    fi
    if ! new="$(jq --arg e "$entry" '
        .plugin = (
            if (.plugin | type) == "array" then .plugin
            elif (.plugin | type) == "string" then [.plugin]
            elif .plugin == null then []
            else error("plugin must be an array")
            end
        ) + [$e]
    ' <<<"$current")"; then
        log_console 'setup_ponytail' "Could not update $opencode_config" >&2
        return 1
    fi
    mkdir -p "$(dirname "$opencode_config")"
    if ! tmp="$(mktemp "$opencode_config.XXXXXX")"; then
        return 1
    fi
    if ! jq . <<<"$new" > "$tmp"; then
        rm -f "$tmp"
        return 1
    fi
    if ! mv "$tmp" "$opencode_config"; then
        rm -f "$tmp"
        return 1
    fi
}

install_opencode_plugin() {
    local entry="$1" needle="$2"
    if opencode_has_plugin "$needle"; then
        log_console 'setup_ponytail' "OpenCode: plugin $entry is already installed"
        return 0
    fi
    if (( opencode_major >= 2 )); then
        if ! "$opencode_bin" plugin add "$entry"; then
            record_failure "OpenCode: failed to add plugin $entry"
            return 1
        fi
    else
        if [[ ! -f "$opencode_config" && -f "$opencode_configc" ]]; then
            record_failure "OpenCode: add this entry to $opencode_configc by hand: $entry"
            return 1
        fi
        if ! add_opencode_v1_plugin "$entry"; then
            record_failure "OpenCode: failed to update $opencode_config"
            return 1
        fi
    fi
    if ! opencode_has_plugin "$needle"; then
        record_failure "OpenCode: $entry was not found in the config after install"
        return 1
    fi
    did_work=1
    log_console 'setup_ponytail' "OpenCode: installed plugin $entry"
}

kilo_has_plugin() {
    local file
    for file in "${kilo_configs[@]}"; do
        [[ -f "$file" ]] || continue
        if grep -Fq '@dietrichgebert/ponytail' "$file"; then
            return 0
        fi
    done
    return 1
}

# Claude Code는 공식 플러그인으로 설치하므로 npx skills가 필요 없음
claude_bin=""

install_claude_plugins() {
    if ! claude_bin="$(agent_exe_path claude)"; then
        if [[ -d "$HOME/.claude" ]]; then
            log_console 'setup_ponytail' "Claude Code config exists but the claude command was not found, skipped" >&2
        else
            warn_agent_skipped "Claude Code" claude
        fi
        return 0
    fi
    local spec id marketplace
    for spec in \
        "ponytail@ponytail|DietrichGebert/ponytail"; do
        IFS='|' read -r id marketplace <<<"$spec"
        install_claude_plugin "$id" "$marketplace" || true
    done
}

opencode_bin=""
opencode_major=1

install_opencode() {
    if ! opencode_bin="$(agent_exe_path opencode)"; then
        if [[ -d "$HOME/.config/opencode" ]]; then
            log_console 'setup_ponytail' "OpenCode config exists but the opencode command was not found, skipped" >&2
        else
            warn_agent_skipped "OpenCode" opencode
        fi
        return 0
    fi
    local version major
    version="$("$opencode_bin" --version 2>/dev/null | head -n 1 || true)"
    version="${version#v}"
    major="${version%%.*}"
    case "$major" in
        ''|*[!0-9]*) major=1 ;;
    esac
    opencode_major="$major"
    if (( opencode_major < 2 )); then
        log_console 'setup_ponytail' "OpenCode V1 detected; plugins use the plugin array in $opencode_config"
    fi
    install_opencode_plugin '@dietrichgebert/ponytail' '@dietrichgebert/ponytail' || true
}

kilo_bin=""

install_kilo() {
    if ! kilo_bin="$(agent_exe_path kilo)"; then
        if [[ -d "$HOME/.config/kilo" ]]; then
            record_failure "Kilo: kilo command not found. Run setup_kilo_cli.sh first"
        else
            warn_agent_skipped "Kilo" kilo
        fi
        return 0
    fi
    if kilo_has_plugin; then
        log_console 'setup_ponytail' "Kilo: plugin @dietrichgebert/ponytail is already installed"
    elif ! "$kilo_bin" plugin @dietrichgebert/ponytail --global; then
        record_failure "Kilo: failed to install plugin @dietrichgebert/ponytail"
    elif ! kilo_has_plugin; then
        record_failure "Kilo: @dietrichgebert/ponytail was not found in the config after install"
    else
        did_work=1
        log_console 'setup_ponytail' "Kilo: installed plugin @dietrichgebert/ponytail"
    fi
}

if ! command -v jq >/dev/null 2>&1; then
    log_console 'setup_ponytail' "jq not found. macOS 15 or later includes /usr/bin/jq" >&2
    exit 1
fi

install_claude_plugins || true
install_opencode || true
install_kilo || true

if [[ -n "$failures" ]]; then
    log_console 'setup_ponytail' "Ponytail setup failed:" >&2
    printf '%s' "$failures" >&2
    exit 1
fi
if (( ! did_work )); then
    skip_done "Ponytail is already set up"
fi
log_console 'setup_ponytail' "Ponytail setup done"
