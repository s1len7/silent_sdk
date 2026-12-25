#!/usr/bin/env bash
# 한/영 전환 단축키를 macOS 기본값으로 되돌림
# - 이전 입력 소스 선택: Control+Space
# - 입력 메뉴에서 다음 소스 선택: Control+Option+Space
# 시스템 설정 > 키보드 > 키보드 단축키 > 입력 소스에서 바뀐 값만 되돌리고 다른 단축키는 그대로 둠
# 단축키는 로그인할 때 읽히므로 로그아웃 후 다시 로그인(또는 재부팅)해야 적용됨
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

if ! command -v jq >/dev/null 2>&1; then
    log_console 'setup_input_source_shortcut' "jq not found. macOS 15 or later includes /usr/bin/jq" >&2
    exit 1
fi

domain=com.apple.symbolichotkeys
key=AppleSymbolicHotKeys
previous_parameters="32 49 262144"
next_parameters="32 49 786432"
previous_write="$(printf '%s' "$previous_parameters" | tr ' ' ',')"
next_write="$(printf '%s' "$next_parameters" | tr ' ' ',')"

plist_tmp="$(mktemp "${TMPDIR:-/tmp}/imac-hotkeys.XXXXXX")"
json_tmp="$(mktemp "${TMPDIR:-/tmp}/imac-hotkeys.XXXXXX")"
trap 'rm -f "$plist_tmp" "$json_tmp"' EXIT

current='{}'
if defaults read "$domain" "$key" >"$plist_tmp" 2>/dev/null; then
    if [[ -s "$plist_tmp" ]] && plutil -convert json -o "$json_tmp" "$plist_tmp" >/dev/null 2>&1; then
        current="$(cat "$json_tmp")"
    fi
fi

# 키 60(이전 입력 소스)과 61(다음 입력 소스)이 기본 단축키인지 확인
is_default() {
    jq -e --arg k "$1" --arg p "$2" '
        (.[$k] // {}) as $v
        | ($v.enabled | tostring) == "1"
          and $v.value.type == "standard"
          and ([($v.value.parameters // [])[] | tostring] == ($p | split(" ")))
    ' <<<"$current" >/dev/null 2>&1
}

if is_default 60 "$previous_parameters" && is_default 61 "$next_parameters"; then
    skip_done "Korean/English switch shortcuts are already the macOS defaults (Ctrl+Space, Ctrl+Option+Space)"
fi

defaults write "$domain" "$key" -dict-add 60 \
    "{ enabled = 1; value = { type = standard; parameters = ($previous_write); }; }"
defaults write "$domain" "$key" -dict-add 61 \
    "{ enabled = 1; value = { type = standard; parameters = ($next_write); }; }"
log_console 'setup_input_source_shortcut' "Input source shortcuts reset to the macOS defaults: Ctrl+Space (previous), Ctrl+Option+Space (next)"
echo "Log out and log in again (or reboot) to apply"
