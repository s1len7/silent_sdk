#!/usr/bin/env bash
# imac-27-2019 에이전트 전역 지침서 규칙 (macOS 기본 bash 3.2에서도 동작하게 작성)
# 각 에이전트 설치 스크립트가 자기 설치를 마친 뒤 source해서 agent_rules_apply <키>를 호출함.
# 설치 자체가 실패하면 호출자가 도달하지 않으므로 규칙 파일만 남지 않음.
# 대상과 파일 경로 (desktop의 setup-agent-rules.ps1 목록에서 imac에 설치 모듈이 없는
# OpenClaw를 뺀 8개. 새 에이전트를 추가하면 이 표와 설치 스크립트를 함께 갱신할 것):
#   키          이름            명령     지침서 파일                  @불러오기
#   claude      Claude Code   claude   ~/.claude/CLAUDE.md          1
#   opencode    OpenCode      opencode ~/.config/opencode/AGENTS.md 0 (+opencode.json instructions)
#   kilo        Kilo          kilo     ~/.config/kilo/AGENTS.md     0
#   codex       Codex         codex    ~/.codex/AGENTS.md           0
#   gemini      Gemini CLI    gemini   ~/.gemini/GEMINI.md          0
#   cline       Cline CLI     cline    ~/.agents/AGENTS.md          0
#   antigravity Antigravity   agy      ~/.gemini/AGENTS.md          0
#   kiro        Kiro CLI      kiro-cli ~/.kiro/steering/AGENTS.md  0
# Freebuff와 Hermes는 전역 지침서 파일 경로가 확인되지 않아 넣지 않음.
# 기존 파일 내용은 지우지 않고 마커 블록만 추가·교체함.
# OpenCode는 AGENTS.md 안의 참조를 스스로 따르지 않아 opencode.json의
# "instructions"에도 규칙 경로를 넣음 (desktop과 같은 방식).
# agent_rules_apply의 결과: 성공 0, 실패 1(사유는 stderr). 적용 중 바뀐 게 있으면
# agent_rules_changed가 1, 이미 최신이면 0. 호출자는 1이면 단계를 성공으로,
# 0이면 설치가 이미 돼 있을 때 SKIP(종료 코드 3)으로 끝낼 수 있음.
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

agent_rules_source_file="${BASH_SOURCE[0]:-$0}"
agent_rules_dir="$(cd "$(dirname "$agent_rules_source_file")" && pwd)"
agent_rules_repo="$(cd "$agent_rules_dir/../../.." && pwd)"
agent_rules_path="$agent_rules_repo/AGENTS.md"
agent_rules_block_start='<!-- silent_sdk rules: start -->'
agent_rules_block_end='<!-- silent_sdk rules: end -->'
agent_rules_changed=0

# 규칙 블록 출력. 인자 1이면 Claude Code의 @경로 불러오기, 0이면 경로를 읽으라는 문장
agent_rules_print_block() {
    echo "$agent_rules_block_start"
    echo '## silent_sdk rules'
    echo ''
    echo 'Shared rules for every AI agent on this computer:'
    echo ''
    if [[ "$1" == "1" ]]; then
        echo "@$agent_rules_path"
    else
        echo "Read and follow \`$agent_rules_path\` before starting any task."
    fi
    echo "$agent_rules_block_end"
}

# 블록이 아닌 파일에서 규칙을 가리키는 줄 (마커 없이 desktop 방식으로 이미 넣은 경우)
agent_rules_reference_line() {
    if [[ "$1" == "1" ]]; then
        echo "@$agent_rules_path"
    else
        echo "Read and follow \`$agent_rules_path\` before starting any task."
    fi
}

# 마커 짝이 맞는지 확인. 어긋난 파일은 내용을 잃을 수 있어 건드리지 않음
agent_rules_check_markers() {
    local starts ends
    starts="$(grep -c -Fx "$agent_rules_block_start" "$1" || true)"
    ends="$(grep -c -Fx "$agent_rules_block_end" "$1" || true)"
    if [[ "$starts" != "$ends" ]]; then
        log_console 'lib_agent_rules' "Unbalanced silent_sdk rules markers in $1 ($starts start, $ends end), fix the file first" >&2
        return 1
    fi
}

# 파일이 이미 최신 블록 하나만 갖고 있거나, 마커 없이 규칙 경로를 가리키면 0
agent_rules_file_done() {
    local file="$1" import="$2" starts block_file extracted
    [[ -f "$file" ]] || return 1
    starts="$(grep -c -Fx "$agent_rules_block_start" "$file" || true)"
    if [[ "$starts" == "0" ]]; then
        if grep -Fxq "$(agent_rules_reference_line "$import")" "$file"; then
            return 0
        fi
        return 1
    fi
    [[ "$starts" == "1" ]] || return 1
    block_file="$(mktemp "${TMPDIR:-/tmp}/silent-agent-rules.XXXXXX")" || return 1
    extracted="$(mktemp "${TMPDIR:-/tmp}/silent-agent-rules.XXXXXX")" || { rm -f "$block_file"; return 1; }
    agent_rules_print_block "$import" > "$block_file" || { rm -f "$block_file" "$extracted"; return 1; }
    awk -v start="$agent_rules_block_start" -v end="$agent_rules_block_end" '
        $0 == start { in_block = 1 }
        in_block { print }
        $0 == end { in_block = 0 }
    ' "$file" > "$extracted" || { rm -f "$block_file" "$extracted"; return 1; }
    if cmp -s "$block_file" "$extracted"; then
        rm -f "$block_file" "$extracted"
        return 0
    fi
    rm -f "$block_file" "$extracted"
    return 1
}

# 마커 블록만 새 블록으로 바꾸거나, 없으면 파일 끝에 블록을 붙임
agent_rules_update_file() {
    local file="$1" import="$2" block_file tmp_file
    mkdir -p "$(dirname "$file")" || return 1
    block_file="$(mktemp "${TMPDIR:-/tmp}/silent-agent-rules.XXXXXX")" || return 1
    agent_rules_print_block "$import" > "$block_file" || { rm -f "$block_file"; return 1; }
    tmp_file="$(mktemp "$file.XXXXXX")" || { rm -f "$block_file"; return 1; }
    if [[ -f "$file" ]] && grep -Fxq "$agent_rules_block_start" "$file"; then
        # 첫 블록 자리에서 교체하고, 중복 블록은 지움. 나머지 줄은 그대로 둠
        if ! awk -v start="$agent_rules_block_start" -v end="$agent_rules_block_end" '
            FNR == NR { block = block $0 "\n"; next }
            $0 == start {
                if (!replaced) { printf "%s", block; replaced = 1 }
                in_block = 1
                next
            }
            in_block {
                if ($0 == end) { in_block = 0 }
                next
            }
            { print }
        ' "$block_file" "$file" > "$tmp_file"; then
            rm -f "$block_file" "$tmp_file"
            return 1
        fi
    elif [[ -f "$file" && -s "$file" ]]; then
        cat "$file" > "$tmp_file" || { rm -f "$block_file" "$tmp_file"; return 1; }
        # 기존 내용과 블록 사이에 빈 줄 하나를 둠
        if [[ "$(tail -c 1 "$file")" == "" ]]; then
            echo '' >> "$tmp_file" || { rm -f "$block_file" "$tmp_file"; return 1; }
        else
            printf '\n\n' >> "$tmp_file" || { rm -f "$block_file" "$tmp_file"; return 1; }
        fi
        cat "$block_file" >> "$tmp_file" || { rm -f "$block_file" "$tmp_file"; return 1; }
    else
        cat "$block_file" > "$tmp_file" || { rm -f "$block_file" "$tmp_file"; return 1; }
    fi
    rm -f "$block_file"
    mv "$tmp_file" "$file" || { rm -f "$tmp_file"; return 1; }
}

# 사용법: agent_rules_apply_one <이름> <실행 파일> <지침서 파일> <@불러오기 여부>
agent_rules_apply_one() {
    local name="$1" command_name="$2" file="$3" import="$4"
    if ! command -v "$command_name" >/dev/null 2>&1; then
        log_console 'lib_agent_rules' "$name is not installed ($command_name not found), cannot apply the silent_sdk rules" >&2
        return 1
    fi
    agent_rules_changed=0
    if [[ -f "$file" ]]; then
        agent_rules_check_markers "$file" || return 1
    fi
    if agent_rules_file_done "$file" "$import"; then
        log_console 'lib_agent_rules' "$name: $file already refers to the rules"
    else
        agent_rules_update_file "$file" "$import" || return 1
        agent_rules_changed=1
        log_console 'lib_agent_rules' "$name: added the rules reference to $file"
    fi
}

# OpenCode 설정 파일의 "instructions"에 규칙 경로가 있으면 0, 없으면 1, 잘못됐으면 2
agent_rules_opencode_config_done() {
    local config_file="$1"
    [[ -s "$config_file" ]] || return 1
    if ! jq -e 'type == "object"' "$config_file" >/dev/null 2>&1; then
        log_console 'lib_agent_rules' "Invalid JSON in $config_file, fix or remove it" >&2
        return 2
    fi
    if ! jq -e '(.instructions // []) | type == "array"' "$config_file" >/dev/null 2>&1; then
        log_console 'lib_agent_rules' "Invalid \"instructions\" in $config_file (not an array), fix or remove it" >&2
        return 2
    fi
    if jq -e --arg path "$agent_rules_path" '(.instructions // []) | index($path) != null' \
        "$config_file" >/dev/null; then
        return 0
    fi
    return 1
}

agent_rules_apply_opencode_config() {
    local config_file="$HOME/.config/opencode/opencode.json" config tmp_file status
    if ! command -v opencode >/dev/null 2>&1; then
        log_console 'lib_agent_rules' "OpenCode is not installed (opencode not found), cannot apply the silent_sdk rules" >&2
        return 1
    fi
    # jq는 macOS 15부터 기본 포함 (/usr/bin/jq)
    if ! command -v jq >/dev/null 2>&1; then
        log_console 'lib_agent_rules' "jq not found. macOS 15 or later includes /usr/bin/jq" >&2
        return 1
    fi
    agent_rules_opencode_config_done "$config_file"
    status=$?
    if (( status == 0 )); then
        log_console 'lib_agent_rules' "OpenCode: $config_file already lists the rules in \"instructions\""
        return 0
    fi
    if (( status != 1 )); then
        return 1
    fi
    if [[ -s "$config_file" ]]; then
        config="$(cat "$config_file")" || return 1
    else
        config='{"$schema": "https://opencode.ai/config.json"}'
    fi
    mkdir -p "$(dirname "$config_file")" || return 1
    tmp_file="$(mktemp "$config_file.XXXXXX")" || return 1
    # 다른 키는 그대로 두고 규칙 경로만 뒤에 붙임
    if ! jq --arg path "$agent_rules_path" '.instructions = ((.instructions // []) + [$path])' \
        <<<"$config" > "$tmp_file"; then
        rm -f "$tmp_file"
        log_console 'lib_agent_rules' "Failed to add the rules to the \"instructions\" in $config_file" >&2
        return 1
    fi
    mv "$tmp_file" "$config_file" || { rm -f "$tmp_file"; return 1; }
    agent_rules_changed=1
    log_console 'lib_agent_rules' "OpenCode: added the rules to the \"instructions\" in $config_file"
}

# 사용법: agent_rules_apply <키> (키 표는 파일 상단 주석 참고)
agent_rules_apply() {
    agent_rules_changed=0
    case "$1" in
        claude)
            agent_rules_apply_one 'Claude Code' claude "$HOME/.claude/CLAUDE.md" 1
            ;;
        opencode)
            agent_rules_apply_one 'OpenCode' opencode "$HOME/.config/opencode/AGENTS.md" 0 || return 1
            agent_rules_apply_opencode_config
            ;;
        kilo)
            agent_rules_apply_one 'Kilo' kilo "$HOME/.config/kilo/AGENTS.md" 0
            ;;
        codex)
            agent_rules_apply_one 'Codex' codex "$HOME/.codex/AGENTS.md" 0
            ;;
        gemini)
            agent_rules_apply_one 'Gemini CLI' gemini "$HOME/.gemini/GEMINI.md" 0
            ;;
        cline)
            # Cline CLI는 전역 규칙을 ~/.agents/AGENTS.md에서 읽음
            agent_rules_apply_one 'Cline CLI' cline "$HOME/.agents/AGENTS.md" 0
            ;;
        antigravity)
            # Antigravity CLI는 전역 규칙을 ~/.gemini/AGENTS.md에서 읽음
            agent_rules_apply_one 'Antigravity CLI' agy "$HOME/.gemini/AGENTS.md" 0
            ;;
        kiro)
            # Kiro CLI는 전역 규칙을 ~/.kiro/steering/AGENTS.md에서 읽음 (항상 포함됨)
            agent_rules_apply_one 'Kiro CLI' kiro-cli "$HOME/.kiro/steering/AGENTS.md" 0
            ;;
        *)
            log_console 'lib_agent_rules' "Unknown agent for the silent_sdk rules: $1" >&2
            return 1
            ;;
    esac
}
