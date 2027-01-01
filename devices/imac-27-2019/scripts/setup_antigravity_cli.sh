#!/usr/bin/env bash
# Antigravity CLI(agy) 설치 (공식 배포 매니페스트, 사용자 권한)
# - 공식 설치 스크립트(https://antigravity.google/cli/install.sh)와 같은 매니페스트에서 최신 바이너리를 받아 SHA-512를 확인
# - ~/.local/bin/agy에 두고, 셸 프로필은 건드리지 않도록 `agy install --skip-path --skip-aliases`로 실행
#   (이 장비 규칙: 셸 프로필은 사용자 확인 없이 수정하지 않음. ~/.local/bin은 setup_shell_path가 PATH에 추가함)
# - 로그인·API 키는 설정하지 않음 (첫 실행에서 Google 계정으로 로그인)
# - 이미 설치돼 있으면 설치는 건너뛰고 규칙 블록만 검사·갱신함
# Docs: https://antigravity.google/docs/getting-started/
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

PATH="$LOCAL_BIN:$PATH"

already_installed=0
if command -v agy >/dev/null 2>&1; then
    already_installed=1
else
    # 공식 설치 스크립트와 같은 매니페스트 (플랫폼별 최신 버전·다운로드 주소·SHA-512)
    manifest_base='https://antigravity-cli-auto-updater-974169037036.us-central1.run.app'
    case "$(uname -s)" in
        Darwin) os='darwin' ;;
        *) log_console 'setup_antigravity_cli' "Unsupported operating system: $(uname -s)" >&2; exit 1 ;;
    esac
    case "$(uname -m)" in
        x86_64|amd64) arch='amd64' ;;
        arm64|aarch64) arch='arm64' ;;
        *) log_console 'setup_antigravity_cli' "Unsupported architecture: $(uname -m)" >&2; exit 1 ;;
    esac

    manifest="$(curl -fsSL --max-time 30 "$manifest_base/manifests/${os}_${arch}.json")"
    # jq 없이 매니페스트에서 값만 꺼냄 (macOS 기본 환경)
    json_value() {
        printf '%s\n' "$1" | sed -n 's/.*"'"$2"'"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p'
    }
    version="$(json_value "$manifest" version)"
    url="$(json_value "$manifest" url)"
    sha512="$(json_value "$manifest" sha512)"
    if [[ -z "$url" || -z "$sha512" ]]; then
        log_console 'setup_antigravity_cli' "Failed to parse the release manifest from $manifest_base" >&2
        exit 1
    fi

    tmp_dir="$(mktemp -d "${TMPDIR:-/tmp}/antigravity.XXXXXX")"
    trap 'rm -rf "$tmp_dir"' EXIT
    payload="$tmp_dir/download"
    log_console 'setup_antigravity_cli' "Downloading Antigravity CLI $version"
    curl -fsSL --max-time 600 "$url" -o "$payload"

    actual="$(shasum -a 512 "$payload" | cut -d' ' -f1)"
    if [[ "$actual" != "$sha512" ]]; then
        log_console 'setup_antigravity_cli' "Checksum verification failed for $url" >&2
        exit 1
    fi

    # 아카이브(tar.gz)면 안의 antigravity 바이너리를, 아니면 받은 파일을 그대로 씀 (공식 설치 스크립트와 같은 구성)
    binary="$payload"
    case "$url" in
        *.tar.gz*)
            tar -xzf "$payload" -C "$tmp_dir" antigravity
            binary="$tmp_dir/antigravity"
            ;;
    esac

    mkdir -p "$LOCAL_BIN"
    cp "$binary" "$LOCAL_BIN/agy"
    chmod +x "$LOCAL_BIN/agy"
    # macOS Gatekeeper 격리 속성 제거 (공식 설치 스크립트와 동일)
    xattr -d com.apple.quarantine "$LOCAL_BIN/agy" 2>/dev/null || true

    # PATH는 setup_shell_path가, 별칭은 쓰지 않으므로 셸 프로필은 수정하지 않음
    "$LOCAL_BIN/agy" install --skip-path --skip-aliases \
        || log_console 'setup_antigravity_cli' "Warning: agy install did not finish (the binary is installed)" >&2

    agy --version
fi

# 텔레메트리: 개인 계정은 Enable Telemetry가 기본 켜짐. ~/.gemini/antigravity-cli/settings.json의
# enableTelemetry = false로 로컬 설정을 끔 (계정 쪽 선택이 우선할 수 있어 /config도 확인)
json_set_values "$HOME/.gemini/antigravity-cli/settings.json" '{"enableTelemetry":false}'
telemetry_changed=$json_config_changed

# 설치가 끝난 뒤에만 규칙을 적용함 (설치 실패 시 규칙 파일만 남지 않게)
rules_status=0
agent_rules_apply antigravity || rules_status=$?
if (( rules_status != 0 )); then
    log_console 'setup_antigravity_cli' "Failed to apply the silent_sdk rules to Antigravity CLI. See the message above" >&2
    exit 1
fi
if (( already_installed && agent_rules_changed == 0 && telemetry_changed == 0 )); then
    skip_done "Antigravity CLI is already installed ($(command -v agy)) and the rules are already applied"
fi
log_console 'setup_antigravity_cli' "Antigravity CLI setup done: run 'agy' in a new terminal"
