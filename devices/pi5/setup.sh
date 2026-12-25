#!/usr/bin/env bash
# 전체 설치 스크립트: modules 목록의 모듈을 순서대로 실행
# 실패한 모듈이 있어도 다음 모듈을 계속 실행하고, 끝에 모듈별 결과(OK / SKIP / FAIL)를 요약함
# 모듈은 이미 설정돼 있으면 종료 코드 3으로 끝나며 SKIP으로 표시됨 (다시 실행하면 실패한 모듈만 다시 설치됨)
# 로그: 저장소 logs/pi5-<시각>/setup.log
# 사용법: sudo bash setup.sh
#   curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/pi5/setup.sh | sudo bash
#   처럼 파일 없이 실행하면 git을 설치하고 저장소를 ~/silent_sdk에 받은 뒤 그 안의 setup.sh를 실행함
set -uo pipefail

# 로그 형식 함수는 tools/silent-log/silent-log.sh가 원본이다. 못 찾으면 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    _silent_log="$(dirname "${BASH_SOURCE[0]:-}")/../../tools/silent-log/silent-log.sh"
    if [[ -f "${BASH_SOURCE[0]:-}" && -f "$_silent_log" ]]; then
        # shellcheck source=/dev/null
        source "$_silent_log" 2>/dev/null || true
    fi
    unset _silent_log
    declare -F log_console >/dev/null 2>&1 || log_console() { printf '%s\n' "${2:-}"; }
fi

if [[ $EUID -ne 0 ]]; then
    log_console 'setup' "Root privileges required. Run with sudo: sudo bash $0" >&2
    exit 1
fi

# 파일 없이(curl | sudo bash) 실행된 경우: git을 설치하고 저장소를 받은 뒤(이미 git clone이면 pull),
# 받은 setup.sh로 다시 실행 (저장소 안의 파일을 직접 실행할 때는 이 부분을 지나지 않음)
if [[ ! -f "${BASH_SOURCE[0]:-}" ]]; then
    # sudo로 실행해도 저장소는 sudo한 사용자의 홈에 받음 (root로 직접 로그인했으면 root 홈)
    install_dir="$HOME/silent_sdk"
    if [[ -n "${SUDO_USER:-}" ]]; then
        user_home="$(getent passwd "$SUDO_USER" 2>/dev/null | cut -d: -f6)"
        [[ -n "$user_home" ]] && install_dir="$user_home/silent_sdk"
    fi

    # root가 아니면 sudo로 설치 (generic-ubuntu처럼 sudo 없이 실행하는 장비 대비)
    run_root() {
        if [[ $EUID -eq 0 ]]; then "$@"; else sudo "$@"; fi
    }

    if ! command -v git >/dev/null; then
        log_console 'setup' "Installing git"
        if ! { run_root apt-get update && DEBIAN_FRONTEND=noninteractive run_root apt-get install -y git; }; then
            log_console 'setup' "Failed to install git" >&2
            exit 1
        fi
    fi

    if [[ -d "$install_dir/.git" ]]; then
        log_console 'setup' "Updating the repository in $install_dir"
        if ! git -C "$install_dir" pull --ff-only; then
            log_console 'setup' "git pull failed. Continuing with the existing files in $install_dir" >&2
        fi
    else
        # 새로 clone한 뒤 교체: 예전에 압축 파일로 받은 폴더도 git clone으로 바뀜
        new_dir="$(mktemp -d)"
        log_console 'setup' "Cloning the repository to $install_dir"
        if ! git clone https://github.com/s1len7/silent_sdk.git "$new_dir"; then
            rm -rf "$new_dir"
            log_console 'setup' "Failed to clone the repository" >&2
            exit 1
        fi
        # git에 없는 .env(설정)와 logs(이전 실행 기록)는 이전 폴더에서 옮겨 옴
        if [[ -d "$install_dir" ]]; then
            while IFS= read -r -d '' env_file; do
                rel="${env_file#"$install_dir"/}"
                mkdir -p "$new_dir/$(dirname "$rel")"
                cp -p "$env_file" "$new_dir/$rel"
            done < <(find "$install_dir" -type f -name .env -print0)
            [[ -d "$install_dir/logs" ]] && cp -a "$install_dir/logs/." "$new_dir/logs/"
            cd /
            rm -rf "$install_dir"
        fi
        mv "$new_dir" "$install_dir"
        chmod 755 "$install_dir"
    fi

    # sudo한 사용자의 홈에 받았으면 그 사용자 소유로 (사용자가 git pull·편집할 수 있게)
    if [[ -n "${SUDO_USER:-}" ]]; then
        chown -R "$SUDO_USER:" "$install_dir"
    fi

    exec bash "$install_dir/devices/pi5/setup.sh"
fi

device_dir="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$device_dir/../.." && pwd)"
log_dir="$repo/logs/pi5-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$log_dir"
# 저장소 소유자가 로그를 읽고 지울 수 있게 함
chown -R "${SUDO_USER:-root}:" "$repo/logs"

# 이후 모든 출력을 화면과 로그 파일에 함께 남김
exec > >(tee -a "$log_dir/setup.log") 2>&1

echo "Computer: $(hostname) / User: ${SUDO_USER:-root}"
echo "OS:       $(. /etc/os-release && echo "$PRETTY_NAME") ($(uname -m))"
echo "Repo:     $repo @ $(git -C "$repo" rev-parse --short HEAD 2>/dev/null || echo unknown)"
echo "Logs:     $log_dir"

# 실행할 모듈 (위에서부터 순서대로 실행, 새 모듈은 여기에 한 줄 추가)
# 이름만 쓰면 이 장비의 scripts/<이름>.sh, '/'가 들어가면 이 장비 폴더 기준 상대 경로(.sh 생략)
# 라즈베리파이 공통 모듈은 pi4-display/scripts에 두고 함께 씀
modules=(
    ../pi4-display/scripts/setup_boot_beep
    ../pi4-display/scripts/setup_sftp
    ../pi4-display/scripts/setup_korean_font
    ../pi4-display/scripts/setup_korean_input
    setup_vscode
    setup_vscode_autostart
    ../pi4-display/scripts/setup_shutdown_shortcut
    ../pi4-display/scripts/setup_opencode
    # Kilo CLI는 OpenCode 모듈이 설치한 Node.js·npm을 씀 (라즈베리파이 공통 모듈)
    ../pi4-display/scripts/setup_kilo_cli
    # Docker 메모리 상한(mem_limit)이 OpenClaw용으로 필요해 일단 비활성화 (재부팅 필요)
    # setup_memory_cgroup
    ../pi4-display/scripts/setup_docker
    # setup_openclaw
    setup_tailscale
)
source "$repo/devices/_shared/run_modules.sh"
run_modules "$device_dir" scripts 24 "${modules[@]}"

# 실패한 모듈이 있으면 종료 코드 1 (자동화가 성공 여부를 판단할 수 있게)
exit $((run_failed > 0))
