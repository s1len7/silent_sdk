#!/usr/bin/env bash
# Anthropic 문서·예제 스킬 설치 (Claude Code, OpenCode, Kilo)
# - Claude Code: 공식 마켓플레이스에서 document-skills, example-skills 설치
# - OpenCode·Kilo: Anthropic 스킬을 npx skills로 설치
# - 설치는 사용자 범위로 하고, 이미 있는 항목은 건너뛰고 빠진 항목만 처리
# - npx skills는 Node.js 22.20 이상이 필요 (setup_nodejs가 최신 LTS 설치)
# - jq는 macOS 15부터 기본 포함 (/usr/bin/jq)
# Docs: https://github.com/anthropics/skills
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

anthropic_skills=(
    xlsx docx pptx pdf
    algorithmic-art brand-guidelines canvas-design doc-coauthoring
    frontend-design internal-comms mcp-builder skill-creator
    slack-gif-creator theme-factory web-artifacts-builder webapp-testing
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
    log_console 'setup_anthropic_skills' "Installing $source skills for $agent"
    if ! (cd "$repo_root" && npx --yes skills@latest add "$source" -a "$agent" -y "${args[@]}"); then
        log_console 'setup_anthropic_skills' "npx skills add $source for $agent failed" >&2
        return 1
    fi
    did_work=1
}

ensure_anthropic_skills() {
    local agent="$1" label="$2"
    if skills_present "$agents_skills" "${anthropic_skills[@]}"; then
        log_console 'setup_anthropic_skills' "$label: Anthropic skills are already installed"
        return 0
    fi
    if ! ensure_npx; then
        return 1
    fi
    if ! install_skill_set "$agent" "anthropics/skills" "${anthropic_skills[@]}"; then
        record_failure "$label: failed to install Anthropic skills"
        return 1
    fi
    if ! skills_present "$agents_skills" "${anthropic_skills[@]}"; then
        record_failure "$label: Anthropic skills were not all found in $agents_skills"
        return 1
    fi
    log_console 'setup_anthropic_skills' "$label: installed Anthropic skills"
}

claude_plugin_ids() {
    local out
    if ! out="$(cd "$repo_root" && "$claude_bin" plugin list --json 2>/dev/null)"; then
        log_console 'setup_anthropic_skills' "claude plugin list --json failed" >&2
        return 2
    fi
    [[ -n "$out" ]] || return 0
    if ! printf '%s\n' "$out" | jq -r '.[]? | select(.scope == "project") | .id // empty'; then
        log_console 'setup_anthropic_skills' "Could not parse claude plugin list --json" >&2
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
        log_console 'setup_anthropic_skills' "Claude Code: plugin $id is already installed"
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
    log_console 'setup_anthropic_skills' "Claude Code: installed plugin $id"
}

# Claude Code는 공식 플러그인으로 설치하므로 npx skills가 필요 없음
claude_bin=""

install_claude_plugins() {
    if ! claude_bin="$(agent_exe_path claude)"; then
        if [[ -d "$HOME/.claude" ]]; then
            log_console 'setup_anthropic_skills' "Claude Code config exists but the claude command was not found, skipped" >&2
        else
            warn_agent_skipped "Claude Code" claude
        fi
        return 0
    fi
    local spec id marketplace
    for spec in \
        "document-skills@anthropic-agent-skills|anthropics/skills" \
        "example-skills@anthropic-agent-skills|anthropics/skills"; do
        IFS='|' read -r id marketplace <<<"$spec"
        install_claude_plugin "$id" "$marketplace" || true
    done
}

opencode_bin=""

install_opencode() {
    if ! opencode_bin="$(agent_exe_path opencode)"; then
        if [[ -d "$HOME/.config/opencode" ]]; then
            log_console 'setup_anthropic_skills' "OpenCode config exists but the opencode command was not found, skipped" >&2
        else
            warn_agent_skipped "OpenCode" opencode
        fi
        return 0
    fi
    ensure_anthropic_skills opencode OpenCode || true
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
    ensure_anthropic_skills kilo Kilo || true
}

if ! command -v jq >/dev/null 2>&1; then
    log_console 'setup_anthropic_skills' "jq not found. macOS 15 or later includes /usr/bin/jq" >&2
    exit 1
fi

install_claude_plugins || true
install_opencode || true
install_kilo || true

if [[ -n "$failures" ]]; then
    log_console 'setup_anthropic_skills' "Anthropic skills setup failed:" >&2
    printf '%s' "$failures" >&2
    exit 1
fi
if (( ! did_work )); then
    skip_done "Anthropic skills is already set up"
fi
log_console 'setup_anthropic_skills' "Anthropic skills setup done"
