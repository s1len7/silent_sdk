#!/usr/bin/env bash
# fluent-korean 한국어 지침을 이 장비의 모든 AI 에이전트에 켜고 끄거나 상태를 보여줌
#
#   toggle-fluent-korean.sh on  [에이전트]   블록 삽입 또는 최신 본문으로 교체
#   toggle-fluent-korean.sh off [에이전트]   블록 제거
#   toggle-fluent-korean.sh status           에이전트별 ON / STALE / OFF 표시
#
# 에이전트 표는 devices/imac-27-2019/scripts/lib_agent_rules.sh의 표와 같은
# 대상이다. 그쪽에 에이전트가 늘면 여기도 함께 늘릴 것.
# 블록 본문은 이 스크립트 옆의 fluent-korean.md다. 그 파일을 고치면 모든
# 에이전트가 STALE이 되고, on을 다시 실행하면 동기화된다.
# on/off 선택은 tools/fluent-korean/fluent-korean.state에 기록해 셋업 모듈이
# 되돌리지 않게 한다. status는 항상 실제 파일을 읽어 판정한다.
set -euo pipefail

action="${1:-}"
agent_arg="${2:-}"
case "$action" in
    on|off|status) ;;
    *)
        echo "Usage: $0 on|off|status [agent]" >&2
        exit 1
        ;;
esac

script_dir="$(cd "$(dirname "$0")" && pwd)"
body_file="$script_dir/fluent-korean.md"
state_file="$(cd "$(dirname "$0")" && pwd)/fluent-korean.state"
block_start='<!-- silent_sdk:fluent-korean:start -->'
block_end='<!-- silent_sdk:fluent-korean:end -->'

# 이름|홈 폴더|전역 지침 파일
agents=(
    "Claude Code|$HOME/.claude|$HOME/.claude/CLAUDE.md"
    "OpenCode|$HOME/.config/opencode|$HOME/.config/opencode/AGENTS.md"
    "Kilo|$HOME/.config/kilo|$HOME/.config/kilo/AGENTS.md"
    "Codex|$HOME/.codex|$HOME/.codex/AGENTS.md"
    "Gemini CLI|$HOME/.gemini|$HOME/.muse/GEMINI.md"
    "Cline CLI|$HOME/.cline|$HOME/.agents/AGENTS.md"
    "Antigravity CLI|$HOME/.muse/antigravity-cli|$HOME/.muse/AGENTS.md"
    "Kiro CLI|$HOME/.kiro|$HOME/.kiro/steering/AGENTS.md"
)

block_file="$(mktemp)"
trap 'rm -f "$block_file"' EXIT
{
    echo "$block_start"
    # 본문 앞뒤 빈 줄 제거
    awk 'NF { p = 1 } p' "$body_file" | awk '{ lines[NR] = $0 } END { last = NR; while (last > 0 && lines[last] !~ /[^ \t]/) last--; for (i = 1; i <= last; i++) print lines[i] }'
    echo "$block_end"
} > "$block_file"

# ON: 블록이 있고 최신. STALE: 블록은 있으나 본문이 다름.
# OFF: 블록 없음. NOT INSTALLED: 에이전트 홈 폴더 없음
fluent_state() {
    local home_dir="$1" file="$2" extracted
    [[ -d "$home_dir" ]] || { echo 'NOT INSTALLED'; return; }
    [[ -f "$file" ]] || { echo 'OFF'; return; }
    grep -Fxq "$block_start" "$file" || { echo 'OFF'; return; }
    extracted="$(mktemp)"
    awk -v start="$block_start" -v end="$block_end" '
        $0 == start { inside = 1 }
        inside { print }
        $0 == end { inside = 0 }
    ' "$file" > "$extracted"
    if cmp -s "$extracted" "$block_file"; then
        echo 'ON'
    else
        echo 'STALE'
    fi
    rm -f "$extracted"
}

write_atomic() {
    local file="$1" tmp_file
    mkdir -p "$(dirname "$file")"
    tmp_file="$(mktemp "$(dirname "$file")/.fluent-korean.XXXXXX")"
    cat > "$tmp_file"
    if [[ -e "$file" ]]; then
        chmod "$(stat -f %Lp "$file" 2>/dev/null || stat -c %a "$file")" "$tmp_file" 2>/dev/null || true
    fi
    mv "$tmp_file" "$file"
}

record_state() {
    local name="$1" value="$2" tmp_file
    mkdir -p "$(dirname "$state_file")"
    tmp_file="$(mktemp)"
    if [[ -f "$state_file" ]]; then
        grep -v "^${name}=" "$state_file" > "$tmp_file" || true
    fi
    echo "${name}=${value}" >> "$tmp_file"
    sort "$tmp_file" | write_atomic "$state_file"
    rm -f "$tmp_file"
}

fluent_on() {
    local name="$1" file="$2"
    if [[ -f "$file" ]] && grep -Fxq "$block_start" "$file"; then
        if [[ "$(fluent_state "$(dirname "$file")" "$file")" == 'ON' ]]; then
            echo "$name: already ON"
            record_state "$name" on
            return
        fi
        awk -v start="$block_start" -v end="$block_end" -v block="$block_file" '
            $0 == start { while ((getline line < block) > 0) print line; inside = 1; next }
            $0 == end { inside = 0; next }
            !inside { print }
        ' "$file" | write_atomic "$file"
        echo "$name: refreshed the fluent-korean block in $file"
    else
        {
            if [[ -s "$file" ]]; then
                cat "$file"
                # 마지막 줄이 빈 줄이 아니면 빈 줄 하나로 구분
                [[ -n "$(tail -c 1 "$file")" ]] && echo
                echo
            fi
            cat "$block_file"
        } | write_atomic "$file"
        echo "$name: added the fluent-korean block to $file"
    fi
    record_state "$name" on
}

fluent_off() {
    local name="$1" file="$2"
    if [[ -f "$file" ]] && grep -Fxq "$block_start" "$file"; then
        awk -v start="$block_start" -v end="$block_end" '
            $0 == start { inside = 1; next }
            $0 == end { inside = 0; next }
            !inside { print }
        ' "$file" | write_atomic "$file"
        echo "$name: removed the fluent-korean block from $file"
    else
        echo "$name: already OFF"
    fi
    record_state "$name" off
}

found=0
for entry in "${agents[@]}"; do
    name="${entry%%|*}"
    rest="${entry#*|}"
    home_dir="${rest%%|*}"
    file="${rest#*|}"
    if [[ -n "$agent_arg" ]]; then
        # 대소문자 무시 비교 (bash 3.2 호환)
        lower_name="$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]')"
        lower_arg="$(printf '%s' "$agent_arg" | tr '[:upper:]' '[:lower:]')"
        [[ "$lower_name" == "$lower_arg" ]] || continue
    fi
    found=1
    state="$(fluent_state "$home_dir" "$file")"
    case "$action" in
        status)
            printf '%-16s %s\n' "$name" "$state"
            ;;
        on)
            if [[ "$state" == 'NOT INSTALLED' ]]; then
                echo "$name: not installed, skipped"
            else
                fluent_on "$name" "$file"
            fi
            ;;
        off)
            if [[ "$state" == 'NOT INSTALLED' ]]; then
                echo "$name: not installed, skipped"
            else
                fluent_off "$name" "$file"
            fi
            ;;
    esac
done

if [[ "$found" -eq 0 ]]; then
    echo "Unknown agent '$agent_arg'" >&2
    exit 1
fi
if [[ "$action" != 'status' ]]; then
    echo 'Start a new agent session for the change to take effect'
fi
