#!/usr/bin/env bash
# Tailscale 설치와 tailnet 로그인 (PEGATRON BYT-T1, Ubuntu Server 24.04 LTS에서 실행)
# 1) 공식 apt 저장소(pkgs.tailscale.com) 등록 후 설치 2) tailscaled 서비스 실행 3) 로그인
# 로그인: devices/byt-t1/.env의 TS_AUTHKEY가 있으면 그 키로, 없으면 터미널에서 로그인 URL을 띄움 (터미널이 없으면 로그인만 건너뜀)
# 오픈소스: Tailscale — https://tailscale.com, https://github.com/tailscale/tailscale, BSD-3-Clause
# Telemetry: none, Ads: none (이 셋업 스크립트는 텔레메트리·광고를 켜지 않음)
# 사용법: bash scripts/setup_tailscale.sh (root가 아니면 sudo 사용, 비밀번호 없는 sudo 전제)
set -euo pipefail
SKIP_EXIT=3

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다.
# 라이브러리를 못 찾으면(파일만 복사해 배포·curl 실행 등) 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    # shellcheck source=/dev/null
    if ! source "$(dirname "${BASH_SOURCE[0]:-$0}")/../../../tools/silent-log/silent-log.sh" 2>/dev/null; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
fi

if [[ $EUID -ne 0 ]] && ! command -v sudo >/dev/null 2>&1; then
    log_console 'setup_tailscale' "sudo is required to install Tailscale" >&2
    exit 1
fi

run_root() {
    if [[ $EUID -eq 0 ]]; then "$@"; else sudo "$@"; fi
}

env_file="$(cd "$(dirname "$0")/.." && pwd)/.env"
keyring=/usr/share/keyrings/tailscale-archive-keyring.gpg
sources_list=/etc/apt/sources.list.d/tailscale.list

pkgs_installed() {
    local status
    status="$(dpkg-query -W -f='${Status}' tailscale 2>/dev/null || true)"
    grep -q 'install ok installed' <<<"$status"
}

logged_in() {
    local status_json
    status_json="$(run_root tailscale status --json 2>/dev/null || true)"
    grep -q '"BackendState": *"Running"' <<<"$status_json"
}

if pkgs_installed && command -v tailscale >/dev/null 2>&1 && systemctl is-active --quiet tailscaled && logged_in; then
    log_console 'setup_tailscale' "Tailscale is already installed and logged in, skipped"
    exit "$SKIP_EXIT"
fi

# 1. 공식 저장소 등록 후 설치 (이후 업데이트도 apt로 받음)
if pkgs_installed && command -v tailscale >/dev/null 2>&1; then
    log_console 'setup_tailscale' "[1/3] tailscale is already installed"
else
    codename="$(. /etc/os-release && echo "${VERSION_CODENAME:-}")"
    if [[ -z "$codename" ]]; then
        log_console 'setup_tailscale' "VERSION_CODENAME not found in /etc/os-release" >&2
        exit 1
    fi
    distro_id="$(. /etc/os-release && echo "${ID:-debian}")"
    case "$distro_id" in
        ubuntu) repo_name=ubuntu ;;
        raspbian) repo_name=raspbian ;;
        *) repo_name=debian ;;
    esac
    repo_url="https://pkgs.tailscale.com/stable/$repo_name/$codename"
    log_console 'setup_tailscale' "[1/3] Adding the Tailscale repository ($repo_url) and installing tailscale"
    run_root mkdir -p --mode=0755 /usr/share/keyrings
    curl -fsSL --max-time 30 "$repo_url.noarmor.gpg" | run_root tee "$keyring" >/dev/null
    curl -fsSL --max-time 30 "$repo_url.tailscale-keyring.list" | run_root tee "$sources_list" >/dev/null
    run_root apt-get update
    DEBIAN_FRONTEND=noninteractive run_root apt-get install -y tailscale
fi

# 2. 부팅 시 실행되게 서비스 켜기
if systemctl is-enabled --quiet tailscaled && systemctl is-active --quiet tailscaled; then
    log_console 'setup_tailscale' "[2/3] tailscaled is already enabled and running"
else
    log_console 'setup_tailscale' "[2/3] Enabling and starting tailscaled"
    run_root systemctl enable --now tailscaled
fi

# 3. 로그인
if logged_in; then
    log_console 'setup_tailscale' "[3/3] Tailscale is already logged in"
else
    # .env는 source하지 않고 TS_AUTHKEY 줄만 읽음 (따옴표·CR 제거)
    auth_key=""
    if [[ -f "$env_file" ]]; then
        auth_key="$(sed -n 's/^TS_AUTHKEY=//p' "$env_file" | tail -n 1 | tr -d '\r"'"'")"
    fi

    if [[ -n "$auth_key" ]]; then
        log_console 'setup_tailscale' "[3/3] Logging in to Tailscale with TS_AUTHKEY from $env_file"
        # 키가 명령줄(ps)에 보이지 않게 파일로 넘김
        key_file="$(mktemp)"
        trap 'rm -f "$key_file"' EXIT
        printf '%s' "$auth_key" >"$key_file"
        run_root tailscale up --auth-key="file:$key_file"
    elif [[ -t 0 ]]; then
        log_console 'setup_tailscale' "[3/3] Logging in to Tailscale: open the URL below in a browser"
        run_root tailscale up
    else
        log_console 'setup_tailscale' "[3/3] No TS_AUTHKEY in $env_file and no terminal, login skipped"
        log_console 'setup_tailscale' "Log in later with: sudo tailscale up"
        exit "$SKIP_EXIT"
    fi

    if ! logged_in; then
        log_console 'setup_tailscale' "Tailscale is not logged in after tailscale up" >&2
        exit 1
    fi
fi

log_console 'setup_tailscale' "Tailscale is up: $(run_root tailscale ip -4 2>/dev/null | head -n 1) ($(hostname))"
