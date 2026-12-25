#!/usr/bin/env bash
# ~/.local/bin을 PATH에 추가 (Node.js·Claude Code·OpenCode 명령을 새 터미널에서 바로 쓰기 위함)
# - ~/.zshrc에 같은 줄이 없을 때만 추가하고, 있으면 건너뜀 (다른 내용은 그대로 둠)
# - 현재 셸에는 적용되지 않으므로 새 터미널을 열어야 함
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

profile="$HOME/.zshrc"
path_line='export PATH="$HOME/.local/bin:$PATH"'

if [[ -f "$profile" ]] && grep -qxF "$path_line" "$profile"; then
    skip_done "$LOCAL_BIN is already set in $profile"
fi

mkdir -p "$(dirname "$profile")"
# 기존 파일이 줄바꿈으로 끝나지 않으면 줄이 붙지 않게 먼저 줄바꿈을 넣음
if [[ -s "$profile" && -n "$(tail -c 1 "$profile")" ]]; then
    printf '\n' >> "$profile"
fi
printf '%s\n' "$path_line" >> "$profile"
log_console 'setup_shell_path' "Added $LOCAL_BIN to PATH in $profile"
echo "Open a new terminal to use commands in $LOCAL_BIN"
