#!/usr/bin/env bash
# Bitwarden CLI 공식 네이티브 실행 파일을 사용자 범위에 설치하고 Vaultwarden 서버에 연결
# - bitwarden.com의 macOS x64 zip을 받아 ~/.local/bin/bw에 설치함 (Node.js 불필요, sudo 없음)
# - arm64는 공식 문서가 npm 설치를 안내하므로 여기서 설치하지 않고 실패로 알림
# - desktop 모듈(devices/desktop/scripts/setup-bitwarden-cli.ps1)과 같은 순서:
#   CLI 설치, .env의 VAULTWARDEN_URL 읽기, HTTPS 확인, bw config server로 설정
# - 마스터 암호와 세션 키는 여기서 읽거나 저장하지 않음
# Docs: https://bitwarden.com/help/cli/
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

script_dir="$(cd "$(dirname "$0")" && pwd)"
device_dir="$(cd "$script_dir/.." && pwd)"
env_file="$device_dir/.env"
env_example="$device_dir/.env.example"

PATH="$LOCAL_BIN:$PATH"
bw_path="$LOCAL_BIN/bw"

# 1. 네이티브 실행 파일이 없으면 설치함. 옛 npm 설치가 남긴 링크(~/.local/node를
# 가리키는 심볼릭 링크)는 네이티브 파일로 바꿈
installed_now=0
if [[ -L "$bw_path" || ! -x "$bw_path" ]]; then
    if [[ "$(uname -m)" != "x86_64" ]]; then
        log_console 'setup_bitwarden_cli' "The official native Bitwarden CLI is macOS x64 only, found $(uname -m). On arm64 the official docs say to install with npm instead" >&2
        exit 1
    fi
    log_console 'setup_bitwarden_cli' "Installing the Bitwarden CLI (official native executable, ~/.local/bin)"
    work_dir="$(mktemp -d)"
    trap 'rm -rf "$work_dir"' EXIT
    curl -fL --progress-bar --max-time 600 -o "$work_dir/bw.zip" 'https://bitwarden.com/download/?app=cli&platform=macos'
    log_console 'setup_bitwarden_cli' "Extracting bw.zip"
    unzip -o -q "$work_dir/bw.zip" -d "$work_dir/extract"
    extracted="$work_dir/extract/bw"
    if [[ ! -f "$extracted" ]]; then
        extracted="$(find "$work_dir/extract" -type f -name bw | head -n 1)"
    fi
    if [[ -z "$extracted" || ! -f "$extracted" ]]; then
        log_console 'setup_bitwarden_cli' "bw not found in the downloaded zip" >&2
        exit 1
    fi
    mkdir -p "$LOCAL_BIN"
    rm -f "$bw_path"
    cp "$extracted" "$bw_path"
    chmod +x "$bw_path"
    installed_now=1
    log_console 'setup_bitwarden_cli' "Installed $bw_path"
fi

version="$("$bw_path" --version 2>/dev/null | tail -n 1 || true)"
if [[ -z "$version" ]]; then
    log_console 'setup_bitwarden_cli' "bw --version returned no version. Delete $bw_path and rerun this step" >&2
    exit 1
fi

# 새 터미널 PATH에 ~/.local/bin이 있는지 확인함 (setup_shell_path가 보장하고,
# 셸 프로필은 여기서 고치지 않음)
path_ok=0
grep -q '.local/bin' "$HOME/.zshrc" 2>/dev/null && path_ok=1
if [[ "$path_ok" == "0" ]]; then
    log_console 'setup_bitwarden_cli' "$LOCAL_BIN is not on PATH in ~/.zshrc. Run scripts/setup_shell_path.sh, then open a new terminal"
fi

# 2. .env에서 VAULTWARDEN_URL 읽기 (첫 실행이면 예시에서 만듦)
if [[ ! -f "$env_file" ]]; then
    cp "$env_example" "$env_file"
    log_console 'setup_bitwarden_cli' "Created $env_file. Replace the example VAULTWARDEN_URL, then run this step again."
    exit "$SKIP_EXIT"
fi

server_url="$(sed -n 's/^[[:space:]]*VAULTWARDEN_URL[[:space:]]*=[[:space:]]*//p' "$env_file" | tail -n 1 | tr -d '\r"' | sed 's/[[:space:]]*$//')"
if [[ -z "$server_url" ]]; then
    log_console 'setup_bitwarden_cli' "VAULTWARDEN_URL is empty in $env_file. Set it, then run this step again."
    exit "$SKIP_EXIT"
fi
if [[ "$server_url" == "https://vaultwarden.<synology-ddns>.synology.me" ]]; then
    log_console 'setup_bitwarden_cli' "Replace the example VAULTWARDEN_URL in $env_file, then run this step again."
    exit "$SKIP_EXIT"
fi
case "$server_url" in
    https://*) ;;
    *) log_console 'setup_bitwarden_cli' "VAULTWARDEN_URL must use HTTPS" >&2; exit 1 ;;
esac
server_url="${server_url%/}"

# 3. Vaultwarden에 연결함 (이미 연결돼 있고 설치·PATH 안내도 없으면 건너뜀)
current_url="$("$bw_path" config server 2>/dev/null || true)"
if [[ "$current_url" == "$server_url" ]]; then
    if [[ "$installed_now" == "0" && "$path_ok" == "1" ]]; then
        skip_done "Bitwarden CLI $version is connected to Vaultwarden"
    fi
    log_console 'setup_bitwarden_cli' "Bitwarden CLI $version is connected to Vaultwarden"
    exit 0
fi

log_console 'setup_bitwarden_cli' "Configuring the Bitwarden CLI server"
"$bw_path" config server "$server_url" >/dev/null
current_url="$("$bw_path" config server 2>/dev/null || true)"
if [[ "$current_url" != "$server_url" ]]; then
    log_console 'setup_bitwarden_cli' "Bitwarden CLI server configuration did not match VAULTWARDEN_URL" >&2
    exit 1
fi
log_console 'setup_bitwarden_cli' "Bitwarden CLI $version is connected to Vaultwarden"
