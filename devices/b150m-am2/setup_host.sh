#!/usr/bin/env bash
# Proxmox 호스트 전체 설치 스크립트: modules 목록의 모듈을 순서대로 실행 (호스트에서 root로 실행)
# 실패한 모듈이 있어도 다음 모듈을 계속 실행하고, 끝에 모듈별 결과(OK / SKIP / FAIL)를 요약함
# 모듈은 이미 설정돼 있으면 종료 코드 3으로 끝나며 SKIP으로 표시됨 (다시 실행하면 실패한 모듈만 다시 설치됨)
# 로그: 저장소 logs/b150m-am2-host-<시각>/setup.log
# 사용법: bash setup_host.sh
#   curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/b150m-am2/setup_host.sh | bash
#   처럼 파일 없이 실행하면 git을 설치하고 저장소를 ~/silent_sdk에 git으로 받은 뒤 그 안의 setup_host.sh를 실행함
#   (저장소 설정 전에는 apt-get update가 실패해 git을 설치할 수 없으므로 저장소 설정 모듈을 먼저 실행함)
set -uo pipefail

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다.
# 라이브러리를 못 찾으면(파일만 복사해 배포·curl 실행 등) 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    # shellcheck source=/dev/null
    if ! source "$(dirname "${BASH_SOURCE[0]:-$0}")/../../tools/silent-log/silent-log.sh" 2>/dev/null; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
fi

if [[ $EUID -ne 0 ]]; then
    log_console 'setup_host' "Root privileges required. Run as root: bash $0" >&2
    exit 1
fi

if ! command -v pveversion >/dev/null; then
    log_console 'setup_host' "Not a Proxmox host. In a VM, run vm/<VM name>/setup_vm.sh instead." >&2
    exit 1
fi

# 파일 없이(curl | bash) 실행된 경우: git을 설치하고 저장소를 git으로 받은 뒤(이미 git clone이면 pull),
# 받은 setup_host.sh로 다시 실행
if [[ ! -f "${BASH_SOURCE[0]:-}" ]]; then
    install_dir="$HOME/silent_sdk"

    if ! command -v git >/dev/null; then
        # 저장소 설정 모듈은 아직 디스크에 없으므로, 모듈이 불러오는 lib.sh와 같은 상대 경로로 임시 폴더에 받아 실행
        module_dir="$(mktemp -d)"
        raw_url=https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/b150m-am2/scripts
        mkdir -p "$module_dir/host"
        if ! curl -fsSL --max-time 60 "$raw_url/lib.sh" -o "$module_dir/lib.sh" \
            || ! curl -fsSL --max-time 60 "$raw_url/host/setup_pve_repo.sh" -o "$module_dir/host/setup_pve_repo.sh"; then
            rm -rf "$module_dir"
            log_console 'setup_host' "Failed to download the repository setup module" >&2
            exit 1
        fi
        bash "$module_dir/host/setup_pve_repo.sh"
        code=$?
        rm -rf "$module_dir"
        # 3: 이미 설정돼 있음 (SKIP)
        if (( code != 0 && code != 3 )); then
            log_console 'setup_host' "Repository setup failed (exit $code)" >&2
            exit 1
        fi
        log_console 'setup_host' "Installing git"
        if ! { apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y git; }; then
            log_console 'setup_host' "Failed to install git" >&2
            exit 1
        fi
    fi

    if [[ -d "$install_dir/.git" ]]; then
        log_console 'setup_host' "Updating the repository in $install_dir"
        if ! git -C "$install_dir" pull --ff-only; then
            log_console 'setup_host' "git pull failed. Continuing with the existing files in $install_dir" >&2
        fi
    else
        # 새로 clone한 뒤 교체: 예전에 압축 파일로 받은 폴더도 git clone으로 바뀜
        new_dir="$(mktemp -d)"
        log_console 'setup_host' "Cloning the repository to $install_dir"
        if ! git clone https://github.com/s1len7/silent_sdk.git "$new_dir"; then
            rm -rf "$new_dir"
            log_console 'setup_host' "Failed to clone the repository" >&2
            exit 1
        fi
        # git에 없는 .env(설정)와 logs(이전 실행 기록)는 이전 폴더에서 옮겨 옴
        if [[ -d "$install_dir" ]]; then
            if [[ -f "$install_dir/devices/b150m-am2/.env" ]]; then
                cp -p "$install_dir/devices/b150m-am2/.env" "$new_dir/devices/b150m-am2/.env"
            fi
            if [[ -d "$install_dir/logs" ]]; then
                cp -a "$install_dir/logs/." "$new_dir/logs/"
            fi
            rm -rf "$install_dir"
        fi
        mv "$new_dir" "$install_dir"
        chmod 755 "$install_dir"
    fi
    exec bash "$install_dir/devices/b150m-am2/setup_host.sh"
fi

device_dir="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$device_dir/../.." && pwd)"
log_dir="$repo/logs/b150m-am2-host-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$log_dir"

# 이후 모든 출력을 화면과 로그 파일에 함께 남김
exec > >(tee -a "$log_dir/setup.log") 2>&1

echo "Computer: $(hostname) / User: root"
echo "OS:       $(. /etc/os-release && echo "$PRETTY_NAME") ($(uname -m)), $(pveversion)"
echo "Repo:     $repo @ $(git -C "$repo" rev-parse --short HEAD 2>/dev/null || echo unknown)"
echo "Logs:     $log_dir"

# 실행할 모듈 (위에서부터 순서대로 실행, 새 모듈은 여기에 한 줄 추가)
modules=(
    # 저장소 설정과 패치를 먼저 한 뒤 (Wi-Fi 패키지 설치에 필요) Wi-Fi 연결, VM 생성 (OpenClaw VM, Docker VM)
    setup_pve_repo
    setup_wifi
    setup_tailscale
    setup_vm_ubuntu_server
    setup_vm_ubuntu_docker
)
source "$repo/devices/_shared/run_modules.sh"
run_modules "$device_dir" scripts/host 28 "${modules[@]}"

# 실패한 모듈이 있으면 종료 코드 1 (자동화가 성공 여부를 판단할 수 있게)
exit $((run_failed > 0))
