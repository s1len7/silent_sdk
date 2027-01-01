#!/usr/bin/env bash
# Docker Engine 설치 + Portainer Agent 실행 스크립트 (Docker 공식 apt 저장소 사용)
# Raspberry Pi OS는 공식 문서가 64-bit는 Debian 설치 안내를, 32-bit는 Debian armhf 패키지를 쓰라고 해서 Debian 저장소를 씀
# 공식 문서: https://docs.docker.com/engine/install/debian/
# 사용법: sudo bash scripts/setup_docker.sh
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
    log_console 'setup_docker' "Root privileges required. Run with sudo: sudo bash $0" >&2
    exit 1
fi

source "$(dirname "$0")/lib.sh"

user_name="${SUDO_USER:-$(whoami)}"
docker_pkgs=(docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin)
# 공식 문서가 설치 전에 지우라고 한, 배포판 기본 저장소의 충돌 패키지
conflict_pkgs=(docker.io docker-compose docker-doc docker-buildx podman-docker containerd runc)
keyring=/etc/apt/keyrings/docker.asc
source_file=/etc/apt/sources.list.d/docker.sources
codename="$(. /etc/os-release && echo "${VERSION_CODENAME:-}")" || codename=""
arch="$(dpkg --print-architecture)"
portainer_image=portainer/agent:2.39.4

# 저장소 등록 파일 내용이 기대값과 같은지 확인 (OS 업그레이드로 codename이 바뀌면 다시 등록)
repo_ready() {
    [[ -n "$codename" && -s "$keyring" ]] || return 1
    cmp -s <(printf '%s\n' \
        "Types: deb" \
        "URIs: https://download.docker.com/linux/debian" \
        "Suites: $codename" \
        "Components: stable" \
        "Architectures: $arch" \
        "Signed-By: $keyring") "$source_file"
}

in_docker_group() {
    [[ " $(id -nG "$user_name" 2>/dev/null) " == *" docker "* ]]
}

installed_conflicts=()
for pkg in "${conflict_pkgs[@]}"; do
    if pkgs_installed "$pkg"; then
        installed_conflicts+=("$pkg")
    fi
done

portainer_running() {
    [[ "$(docker ps --filter name=^portainer_agent$ --filter status=running --format '{{.Image}}' 2>/dev/null)" == "$portainer_image" ]]
}

# 공식 패키지, 저장소 등록, docker 그룹, 서비스 실행, 같은 버전의 Portainer Agent 실행이
# 모두 확인되고 충돌 패키지가 없으면 건너뜀
if pkgs_installed "${docker_pkgs[@]}" && repo_ready \
    && ((${#installed_conflicts[@]} == 0)) && in_docker_group \
    && systemctl is-enabled --quiet docker && systemctl is-active --quiet docker \
    && portainer_running; then
    skip_done "Docker and Portainer Agent are already set up ($(docker --version))"
fi

# 1. Docker 공식 저장소 등록 (공식 문서와 같은 방식)
if repo_ready; then
    log_console 'setup_docker' "[1/5] Docker apt repository is already registered"
elif [[ -z "$codename" ]]; then
    log_console 'setup_docker' "VERSION_CODENAME not found in /etc/os-release" >&2
    exit 1
else
    log_console 'setup_docker' "[1/5] Adding the Docker apt repository (debian $codename $arch)"
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y ca-certificates curl
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL --max-time 30 https://download.docker.com/linux/debian/gpg -o "$keyring"
    chmod a+r "$keyring"
    printf '%s\n' \
        "Types: deb" \
        "URIs: https://download.docker.com/linux/debian" \
        "Suites: $codename" \
        "Components: stable" \
        "Architectures: $arch" \
        "Signed-By: $keyring" >"$source_file"
fi

# 2. 충돌 패키지를 지우고 Docker Engine과 compose 플러그인 설치
#    /var/lib/docker의 이미지·컨테이너·볼륨은 지워지지 않지만, 전환 중 실행 중인 컨테이너는 멈춤
#    (restart 정책이 있는 컨테이너는 Docker가 다시 시작될 때 함께 다시 시작됨)
if pkgs_installed "${docker_pkgs[@]}" && ((${#installed_conflicts[@]} == 0)); then
    log_console 'setup_docker' "[2/5] Docker packages are already installed"
else
    if ((${#installed_conflicts[@]} > 0)); then
        log_console 'setup_docker' "[2/5] Removing conflicting distro packages: ${installed_conflicts[*]}"
        DEBIAN_FRONTEND=noninteractive apt-get remove -y "${installed_conflicts[@]}"
    fi
    if pkgs_installed "${docker_pkgs[@]}"; then
        log_console 'setup_docker' "[2/5] Docker packages are already installed"
    else
        log_console 'setup_docker' "[2/5] Installing ${docker_pkgs[*]}"
        apt-get update
        DEBIAN_FRONTEND=noninteractive apt-get install -y "${docker_pkgs[@]}"
    fi
fi

# 3. 서비스 켜기와 docker 그룹 추가 (sudo 없이 docker 명령 사용, 다시 로그인 후 적용)
if systemctl is-enabled --quiet docker && systemctl is-active --quiet docker; then
    log_console 'setup_docker' "[3/5] docker service is already enabled and running"
else
    log_console 'setup_docker' "[3/5] Enabling and starting the docker service"
    systemctl enable --now docker
fi
if in_docker_group; then
    log_console 'setup_docker' "[3/5] $user_name is already in the docker group"
else
    log_console 'setup_docker' "[3/5] Adding $user_name to the docker group"
    usermod -aG docker "$user_name"
fi

# 4. 동작 테스트
log_console 'setup_docker' "[4/5] Running hello-world test"
docker run --rm hello-world

# 5. Portainer Agent 실행 (같은 버전이 이미 실행 중이면 그대로 둠)
if portainer_running; then
    log_console 'setup_docker' "[5/5] Portainer Agent is already running ($portainer_image)"
else
    log_console 'setup_docker' "[5/5] Starting Portainer Agent on port 9001"
    docker rm -f portainer_agent >/dev/null 2>&1 || true
    docker run -d \
      -p 9001:9001 \
      --name portainer_agent \
      --restart=always \
      -v /var/run/docker.sock:/var/run/docker.sock \
      -v /var/lib/docker/volumes:/var/lib/docker/volumes \
      -v /:/host \
      "$portainer_image"
fi

log_console 'setup_docker' "Docker installed: $(docker --version), $(docker compose version)"
log_console 'setup_docker' "Log out and back in to use docker without sudo."
