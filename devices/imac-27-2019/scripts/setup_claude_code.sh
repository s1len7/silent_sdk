#!/usr/bin/env bash
# Claude Code 설치 + 사용자 전역 설정(~/.claude/settings.json) 적용
# - 설치: 공식 네이티브 설치 스크립트(~/.local/bin/claude, 자동 업데이트됨)
# - 설정: 원본 ../../.claude/settings.template.json의 최상위 키를 덮어쓰고, 나머지 키는 그대로 둠
#   settings.json은 다른 파일을 불러올 수 없어서 원본을 저장소에 두고 키만 복사함
# - 저장소 루트를 permissions.additionalDirectories에 추가 (어느 프로젝트에서든 저장소 규칙·스킬을 읽게)
# - 잘못된 JSON인 settings.json은 덮어쓰지 않고 실패로 끝냄
# - 텔레메트리: 사용 지표와 오류 보고가 기본 켜짐. 원본 env의 DISABLE_TELEMETRY와
#   DISABLE_ERROR_REPORTING으로 끔. env는 키 단위로 병합해 사용자 env 값은 그대로 둠
# - 위험 명령 차단: 원본 permissions deny·ask 규칙을 사용자 규칙과 합치고,
#   PreToolUse 훅(tools/claude-hooks/claude-guard.py)과 그것이 import하는
#   silent_log.py를 ~/.claude/hooks에 복사해 등록함
# - 둘 다 돼 있고 규칙 블록까지 최신이면 SKIP, 하나만 돼 있으면 빠진 것만 처리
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
source "$(dirname "$0")/lib_agent_rules.sh"

script_dir="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$script_dir/../../.." && pwd)"
source_path="$script_dir/../../../.claude/settings.template.json"
settings_dir="$HOME/.claude"
settings_path="$settings_dir/settings.json"
native_bin="$HOME/.local/bin"

# jq는 macOS 15부터 기본 포함 (/usr/bin/jq)
if ! command -v jq >/dev/null 2>&1; then
    log_console 'setup_claude_code' "jq not found. macOS 15 or later includes /usr/bin/jq" >&2
    exit 1
fi
if ! jq -e 'type == "object"' "$source_path" >/dev/null; then
    log_console 'setup_claude_code' "Invalid settings source: $source_path" >&2
    exit 1
fi

# 네이티브 설치 위치가 PATH에 없을 수도 있으므로 이 스크립트 안에서만 추가해 확인
original_path="$PATH"
PATH="$PATH:$native_bin"
installed=0
command -v claude >/dev/null 2>&1 && installed=1

# 현재 설정 (파일이 없거나 비었으면 빈 객체), 잘못된 JSON이면 덮어쓰지 않도록 실패
current='{}'
if [[ -s "$settings_path" ]]; then
    if ! current="$(jq -e 'if type == "object" then . else error("not an object") end' "$settings_path")"; then
        log_console 'setup_claude_code' "Invalid JSON in $settings_path, fix or remove it" >&2
        exit 1
    fi
fi

# 위험 명령 차단 훅 스크립트를 ~/.claude/hooks에 복사하고, 공유 설정의
# 자리표시자 명령을 이 장비 경로로 바꿈 (desktop 모듈과 같은 구조)
guard_source="$script_dir/../../../tools/claude-hooks/claude-guard.py"
guard_dir="$settings_dir/hooks"
guard_path="$guard_dir/claude-guard.py"
guard_changed=0
if [[ ! -f "$guard_path" ]] || ! cmp -s "$guard_source" "$guard_path"; then
    mkdir -p "$guard_dir"
    cp "$guard_source" "$guard_path"
    log_console 'setup_claude_code' "Claude Code: installed guard hook $guard_path"
    guard_changed=1
fi
guard_command="python3 \"$guard_path\""

# claude-guard.py는 같은 폴더의 silent_log를 import한다. 복사본도 함께 설치한다
# (desktop setup-claude-settings.ps1의 같은 블록과 같은 조건·순서)
silent_log_source="$script_dir/../../../tools/claude-hooks/silent_log.py"
silent_log_path="$guard_dir/silent_log.py"
if [[ -f "$silent_log_source" ]] &&
    { [[ ! -f "$silent_log_path" ]] || ! cmp -s "$silent_log_source" "$silent_log_path"; }; then
    mkdir -p "$guard_dir"
    cp "$silent_log_source" "$silent_log_path"
    log_console 'setup_claude_code' "Claude Code: installed silent_log $silent_log_path"
    guard_changed=1
fi

# 원본 키를 덮어쓰되 env·permissions 규칙·hooks는 사용자 값과 합치고,
# 저장소 루트가 없으면 additionalDirectories에 추가한 결과
merged="$(jq --slurpfile src "$source_path" --arg repo "$repo" --arg guard "$guard_command" '
    . as $current
    | . + $src[0]
    | .env = (($current.env // {}) + ($src[0].env // {}))
    | .permissions = (
        ($current.permissions // {})
        + {
            deny: ((($current.permissions.deny // []) + ($src[0].permissions.deny // [])) | unique),
            ask: ((($current.permissions.ask // []) + ($src[0].permissions.ask // [])) | unique)
          }
      )
    | .permissions.additionalDirectories |= (
        (. // [])
        | if any(.[]; rtrimstr("/") == $repo) then . else . + [$repo] end
      )
    | .hooks = (
        ($current.hooks // {})
        + {
            PreToolUse: (
              [($current.hooks.PreToolUse // [])[]
               | select([.hooks[]?.command // "" | contains("claude-guard.py")] | any | not)]
              + [($src[0].hooks.PreToolUse // [])[]
                 | .hooks |= map(if .command == "__CLAUDE_GUARD_COMMAND__"
                                 then .command = $guard else . end)]
            )
          }
      )
' <<<"$current")"
settings_done=0
if [[ "$(jq -S . <<<"$current")" == "$(jq -S . <<<"$merged")" && "$guard_changed" == "0" ]]; then
    settings_done=1
fi

already_done=0
if (( installed && settings_done )); then
    already_done=1
fi

if (( ! installed )); then
    log_console 'setup_claude_code' "Installing Claude Code with the official native installer"
    curl -fsSL --max-time 60 https://claude.ai/install.sh | bash
    if ! command -v claude >/dev/null 2>&1; then
        log_console 'setup_claude_code' "claude not found after install" >&2
        exit 1
    fi
    log_console 'setup_claude_code' "Claude Code installed: $(command -v claude) ($(claude --version 2>/dev/null || echo 'version unknown'))"
fi

if (( ! settings_done )); then
    mkdir -p "$settings_dir"
    # 임시 파일에 쓴 뒤 바꿔 넣어, 중간에 실패해도 기존 파일이 깨지지 않게 함
    tmp_file="$(mktemp "$settings_dir/settings.json.XXXXXX")"
    jq . <<<"$merged" > "$tmp_file"
    mv "$tmp_file" "$settings_path"
    log_console 'setup_claude_code' "Claude Code settings updated: $settings_path (keys: $(jq -r 'keys | join(", ")' "$source_path"), permissions.additionalDirectories)"
fi

# 설치와 설정이 끝난 뒤에만 규칙을 적용함 (설치 실패 시 규칙 파일만 남지 않게)
rules_status=0
agent_rules_apply claude || rules_status=$?
if (( rules_status != 0 )); then
    log_console 'setup_claude_code' "Failed to apply the silent_sdk rules to Claude Code. See the message above" >&2
    exit 1
fi
if (( already_done && agent_rules_changed == 0 )); then
    skip_done "Claude Code is installed ($(command -v claude)), settings and the rules are already set"
fi

# PATH에 네이티브 설치 위치가 없으면 안내만 함 (셸 프로필은 사용자 확인 없이 수정하지 않음)
case ":$original_path:" in
    *":$native_bin:"*) ;;
    *)
        log_console 'setup_claude_code' "$native_bin is not on PATH. Add this line to ~/.zshrc, then open a new terminal:"
        echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
        ;;
esac
