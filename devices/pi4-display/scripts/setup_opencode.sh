#!/usr/bin/env bash
# OpenCode v2 CLI 설치 (공식 설치 스크립트, 사용자 범위)
# 사용자의 ~/.opencode/bin에 설치하고 ~/.local/bin/opencode로 링크
# ~/.local/bin은 Debian 기본 ~/.profile이 PATH에 넣으므로 프로필은 고치지 않음 (폴더가 처음 생기면 다시 로그인해야 PATH에 들어감)
# 사용법: sudo bash scripts/setup_opencode.sh
set -euo pipefail

# 로그 형식 함수는 tools/silent-log/silent-log.sh가 원본이다. 못 찾으면 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    _silent_log="$(dirname "${BASH_SOURCE[0]:-}")/../../../tools/silent-log/silent-log.sh"
    if [[ -f "${BASH_SOURCE[0]:-}" && -f "$_silent_log" ]]; then
        # shellcheck source=/dev/null
        source "$_silent_log" 2>/dev/null || true
    fi
    unset _silent_log
    declare -F log_console >/dev/null 2>&1 || log_console() { printf '%s\n' "${2:-}"; }
fi

if [[ $EUID -ne 0 ]]; then
    log_console 'setup_opencode' "Root privileges required. Run with sudo: sudo bash $0" >&2
    exit 1
fi

source "$(dirname "$0")/lib.sh"

# sudo로 실행해도 sudo한 사용자에게 설치함 (root로 직접 로그인했으면 root)
user="${SUDO_USER:-root}"
user_home="$(getent passwd "$user" | cut -d: -f6)"
if [[ -z "$user_home" || ! -d "$user_home" ]]; then
    log_console 'setup_opencode' "Home directory not found for user $user" >&2
    exit 1
fi
prefix="$user_home/.local"
opencode_bin="$user_home/.opencode/bin/opencode"
link_bin="$prefix/bin/opencode"

# v2가 설치돼 있고 실행되면 건너뜀 (v1은 v2로 교체)
if [[ -x "$opencode_bin" ]] && [[ "$(sudo -u "$user" -H "$opencode_bin" --version 2>/dev/null)" == *v2.* ]]; then
    skip_done "OpenCode v2 is already installed ($opencode_bin)"
fi

# 공식 설치 스크립트: 사용자 권한으로 설치해 파일이 사용자 소유가 되게 함
log_console 'setup_opencode' "Installing OpenCode v2 (official install script) for $user"
sudo -u "$user" -H bash -c 'curl -fsSL --max-time 60 https://opencode.ai/v2/install | bash'
sudo -u "$user" -H mkdir -p "$prefix/bin"
sudo -u "$user" -H ln -sf "$opencode_bin" "$link_bin"

if ! version="$(sudo -u "$user" -H "$opencode_bin" --version 2>/dev/null)"; then
    log_console 'setup_opencode' "OpenCode CLI does not run after install: $opencode_bin" >&2
    exit 1
fi

log_console 'setup_opencode' "OpenCode $version installed at $opencode_bin (linked as $link_bin)"
log_console 'setup_opencode' "Run 'opencode' in a new terminal (log out and back in if the command is not found)."
