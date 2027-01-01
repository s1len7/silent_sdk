#!/usr/bin/env bash
set -euo pipefail

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다.
# 라이브러리를 못 찾으면(파일만 복사해 배포·curl 실행 등) 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    # shellcheck source=/dev/null
    if ! source "$(dirname "${BASH_SOURCE[0]:-$0}")/../../../tools/silent-log/silent-log.sh" 2>/dev/null; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
fi

source "$(dirname "$0")/lib.sh"

if command -v code >/dev/null 2>&1; then
    skip_done "VS Code is already installed"
fi

log_console 'setup_vscode' "Installing VS Code"
if command -v apt-get >/dev/null 2>&1; then
    # Microsoft 저장소가 없을 때만 추가 (스크립트를 다시 실행해도 같은 내용을 다시 쓰지 않음)
    # .list/.sources 어느 형식으로든 이미 있으면 건너뜀
    if ! compgen -G "/etc/apt/sources.list.d/vscode.*" >/dev/null; then
        # wget/gpg는 Ubuntu에 기본 포함이므로 없을 때만 설치
        need=()
        for p in wget gpg; do
            dpkg -s "$p" >/dev/null 2>&1 || need+=("$p")
        done
        if [[ ${#need[@]} -gt 0 ]]; then
            log_console 'setup_vscode' "Installing missing packages: ${need[*]}"
            sudo apt-get update -y
            sudo apt-get install -y "${need[@]}"
        fi
        wget -qO- -T 30 https://packages.microsoft.com/keys/microsoft.asc |
            gpg --dearmor | sudo tee /etc/apt/trusted.gpg.d/packages.microsoft.gpg >/dev/null
        echo "deb [arch=amd64,arm64,armhf signed-by=/etc/apt/trusted.gpg.d/packages.microsoft.gpg] https://packages.microsoft.com/repos/code stable main" |
            sudo tee /etc/apt/sources.list.d/vscode.list >/dev/null
        sudo apt-get update -y
    fi
    sudo apt-get install -y code
elif command -v snap >/dev/null 2>&1; then
    sudo snap install code --classic
else
    log_console 'setup_vscode' "No supported package manager for VS Code; install it manually" >&2
    exit 1
fi

if command -v code >/dev/null 2>&1; then
    log_console 'setup_vscode' "VS Code setup done"
    exit 0
fi
log_console 'setup_vscode' "VS Code not found after install" >&2
exit 1
