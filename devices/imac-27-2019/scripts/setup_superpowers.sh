#!/usr/bin/env bash
# Superpowers 스킬·플러그인 설치 (Claude Code, OpenCode, Kilo)
# - Claude Code: 공식 마켓플레이스에서 superpowers 설치
# - OpenCode: superpowers 플러그인 설치
# - Kilo: Superpowers용 공식 플러그인이 없어 스킬만 npx skills로 설치
# - 설치는 사용자 범위로 하고, 이미 있는 항목은 건너뛰고 빠진 항목만 처리
# - npx skills는 Node.js 22.20 이상이 필요 (setup_nodejs가 최신 LTS 설치)
# - jq는 macOS 15부터 기본 포함 (/usr/bin/jq)
# Docs: https://github.com/obra/superpowers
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

repo_root="$(cd "$(dirname "$0")/../../.." && pwd)"
agents_skills="$repo_root/.agents/skills"
opencode_config="$repo_root/opencode.json"
opencode_configc="$repo_root/opencode.jsonc"

superpowers_skills=(
    brainstorming diagnosing-superpowers dispatching-parallel-agents
    executing-plans finishing-a-development-branch receiving-code-review
    requesting-code-review subagent-driven-development systematic-debugging
    test-driven-development using-git-worktrees using-superpowers
    verification-before-completion writing-plans writing-skills
)

failures=""
did_work=0
npx_state=""

record_failure() {
    failures="${failures}$1"$'\n'
}

# 버전 a가 b 이상이면 성공 (점으로 나눈 세 숫자 비교)
version_at_least() {
    local IFS=. a b i
    read -r -a a <<<"$1"
    read -r -a b <<<"$2"
    for i in 0 1 2; do
        (( ${a[i]:-0} > ${b[i]:-0} )) && return 0
        (( ${a[i]:-0} < ${b[i]:-0} )) && return 1
    done
    return 0
}

# npx skills를 쓸 수 있는 Node.js인지 한 번만 확인
ensure_npx() {
    if [[ "$npx_state" == ok ]]; then
        return 0
    fi
    if [[ "$npx_state" == bad ]]; then
        return 1
    fi
    if ! command -v npx >/dev/null 2>&1; then
        record_failure "npx not found. Run setup_nodejs.sh first"
        npx_state=bad
        return 1
    fi
    local node_version
    node_version="$(node --version 2>/dev/null | sed 's/^v//' || true)"
    if ! version_at_least "$node_version" "22.20.0"; then
        record_failure "Node.js 22.20 or later is required for npx skills (found ${node_version:-unknown})"
        npx_state=bad
        return 1
    fi
    npx_state=ok
    return 0
}

skills_present() {
    local dir="$1"
    shift
    local name
    for name in "$@"; do
        [[ -f "$dir/$name/SKILL.md" ]] || return 1
    done
    return 0
}

# npx skills로 스킬 묶음을 설치 (이미 있으면 호출하지 않음)
install_skill_set() {
    local agent="$1" source="$2"
    shift 2
    local args=()
    local skill
    for skill in "$@"; do
        args+=(--skill "$skill")
    done
    log_console 'setup_superpowers' "Installing $source skills for $agent"
    if ! (cd "$repo_root" && npx --yes skills@latest add "$source" -a "$agent" -y "${args[@]}"); then
        log_console 'setup_superpowers' "npx skills add $source for $agent failed" >&2
        return 1
    fi
    did_work=1
}

claude_plugin_ids() {
    local out
    if ! out="$(cd "$repo_root" && "$claude_bin" plugin list --json 2>/dev/null)"; then
        log_console 'setup_superpowers' "claude plugin list --json failed" >&2
        return 2
    fi
    [[ -n "$out" ]] || return 0
    if ! printf '%s\n' "$out" | jq -r '.[]? | select(.scope == "project") | .id // empty'; then
        log_console 'setup_superpowers' "Could not parse claude plugin list --json" >&2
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
        log_console 'setup_superpowers' "Claude Code: plugin $id is already installed"
        return 0
    else
        status=$?
    fi
    if (( status == 2 )); then
        record_failure "Claude Code: could not list installed plugins"
        return 1
    fi
    if ! (cd "$repo_root" && "$claude_bin" plugin marketplace add "$marketplace" --scope project); then
        record_failure "Claude Code: failed to add marketplace $marketplace"
        return 1
    fi
    # 비대화형 실행에서 설치 명령이 뜨면 자동 수락
    if ! (cd "$repo_root" && "$claude_bin" plugin install "$id" --scope project -y); then
        record_failure "Claude Code: failed to install $id"
        return 1
    fi
    if ! claude_plugin_installed "$id"; then
        record_failure "Claude Code: $id was not listed after install"
        return 1
    fi
    did_work=1
    log_console 'setup_superpowers' "Claude Code: installed plugin $id"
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
            log_console 'setup_superpowers' "Invalid JSON in $opencode_config, fix or remove it" >&2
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
        log_console 'setup_superpowers' "Could not update $opencode_config" >&2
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
        log_console 'setup_superpowers' "OpenCode: plugin $entry is already installed"
        return 0
    fi
    if (( opencode_major >= 2 )); then
        if ! (cd "$repo_root" && "$opencode_bin" plugin add "$entry"); then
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
    log_console 'setup_superpowers' "OpenCode: installed plugin $entry"
}

# Claude Code는 공식 플러그인으로 설치하므로 npx skills가 필요 없음
claude_bin=""

install_claude_plugins() {
    if ! claude_bin="$(agent_exe_path claude)"; then
        if [[ -d "$HOME/.claude" ]]; then
            log_console 'setup_superpowers' "Claude Code config exists but the claude command was not found, skipped" >&2
        else
            warn_agent_skipped "Claude Code" claude
        fi
        return 0
    fi
    local spec id marketplace
    for spec in \
        "superpowers@claude-plugins-official|anthropics/claude-plugins-official"; do
        IFS='|' read -r id marketplace <<<"$spec"
        install_claude_plugin "$id" "$marketplace" || true
    done
}

opencode_bin=""
opencode_major=1

install_opencode() {
    if ! opencode_bin="$(agent_exe_path opencode)"; then
        if [[ -d "$HOME/.config/opencode" ]]; then
            log_console 'setup_superpowers' "OpenCode config exists but the opencode command was not found, skipped" >&2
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
        log_console 'setup_superpowers' "OpenCode V1 detected; plugins use the plugin array in $opencode_config"
    fi
    install_opencode_plugin \
        'superpowers@git+https://github.com/obra/superpowers.git' \
        'superpowers@git+https://github.com/obra/superpowers.git' || true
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
    if skills_present "$agents_skills" "${superpowers_skills[@]}"; then
        log_console 'setup_superpowers' "Kilo: Superpowers skills are already installed"
    elif ! ensure_npx; then
        :
    elif ! install_skill_set kilo "obra/superpowers" "${superpowers_skills[@]}"; then
        record_failure "Kilo: failed to install Superpowers skills"
    elif ! skills_present "$agents_skills" "${superpowers_skills[@]}"; then
        record_failure "Kilo: Superpowers skills were not all found in $agents_skills"
    else
        log_console 'setup_superpowers' "Kilo: installed Superpowers skills"
    fi
}

if ! command -v jq >/dev/null 2>&1; then
    log_console 'setup_superpowers' "jq not found. macOS 15 or later includes /usr/bin/jq" >&2
    exit 1
fi

install_claude_plugins || true
install_opencode || true
install_kilo || true

if [[ -n "$failures" ]]; then
    log_console 'setup_superpowers' "Superpowers setup failed:" >&2
    printf '%s' "$failures" >&2
    exit 1
fi
if (( ! did_work )); then
    skip_done "Superpowers is already set up"
fi
log_console 'setup_superpowers' "Superpowers setup done"
