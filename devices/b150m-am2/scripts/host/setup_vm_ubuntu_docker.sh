#!/usr/bin/env bash
# Docker 서비스용 Ubuntu Server 24.04 VM 생성 스크립트 (Proxmox 호스트에서 root로 실행)
# Proxmox 공식 Cloud-Init 방식: Ubuntu 공식 cloud 이미지를 디스크로 가져오고 cloud-init으로 계정, SSH 키, IP를 설정
# 첫 부팅 때 vendor-data(snippets)로 저장소를 클론해 VM 안의 vm/ubuntu-docker/setup_vm.sh(Docker·서비스 설치)를 실행함
# 값은 devices/b150m-am2/.env에서 읽고(VM 번호·이름·사양은 DOCKER_VM_*, 저장소·계정·SSH 키는 VM_*를 OpenClaw VM과 함께 씀), 없으면 기본값 사용 (.env.example 참고)
# 공식 문서: https://pve.proxmox.com/wiki/Cloud-Init_Support
# 사용법: bash scripts/host/setup_vm_ubuntu_docker.sh
set -euo pipefail

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다.
# 라이브러리를 못 찾으면(파일만 복사해 배포·curl 실행 등) 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    # shellcheck source=/dev/null
    if ! source "$(dirname "${BASH_SOURCE[0]:-$0}")/../../../../tools/silent-log/silent-log.sh" 2>/dev/null; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
fi

if [[ $EUID -ne 0 ]]; then
    log_console 'setup_vm_ubuntu_docker' "Root privileges required. Run as root: bash $0" >&2
    exit 1
fi

source "$(dirname "$0")/../lib.sh"

if ! command -v pveversion >/dev/null; then
    log_console 'setup_vm_ubuntu_docker' "Not a Proxmox host. Run this script on the Proxmox host." >&2
    exit 1
fi

device_dir="$(cd "$(dirname "$0")/../.." && pwd)"
env_file="$device_dir/.env"
if [[ -f "$env_file" ]]; then
    # Windows에서 편집해 CR이 들어갔으면 제거
    sed -i 's/\r$//' "$env_file"
    # shellcheck source=/dev/null
    source "$env_file"
fi

vm_id="${DOCKER_VM_ID:-101}"
# VM 이름은 호스트 이름(mDNS 주소 <이름>.local)으로도 쓰임
vm_name="${DOCKER_VM_NAME:-ubuntu-docker}"
vm_cores="${DOCKER_VM_CORES:-2}"
# Metabase(Java)가 1.2GB 정도를 쓰므로 여유를 둠
vm_memory="${DOCKER_VM_MEMORY_MB:-3072}"
vm_disk="${DOCKER_VM_DISK_GB:-32}"
vm_storage="${VM_STORAGE:-local-lvm}"
vm_bridge="${VM_BRIDGE:-vmbr0}"
vm_user="${VM_USER:-silent}"
ssh_keys_file="${VM_SSH_KEYS_FILE:-/root/.ssh/authorized_keys}"
auto_setup="${DOCKER_VM_AUTO_SETUP:-yes}"

image_url=https://cloud-images.ubuntu.com/noble/current/noble-server-cloudimg-amd64.img
sums_url=https://cloud-images.ubuntu.com/noble/current/SHA256SUMS
# first boot 작업 파일은 기본 local 저장소(경로 /var/lib/vz)의 snippets에 둠
snippet_storage=local
snippet_dir=/var/lib/vz/snippets
snippet_name="b150m-am2-vm-${vm_id}.yaml"

# 같은 번호의 VM이 있으면 건너뜀 (기존 VM은 건드리지 않음)
if qm status "$vm_id" >/dev/null 2>&1; then
    existing="$(qm config "$vm_id" | awk -F': ' '$1 == "name" { print $2 }')"
    if [[ "$existing" != "$vm_name" ]]; then
        log_console 'setup_vm_ubuntu_docker' "VM $vm_id already exists with another name ($existing). Set DOCKER_VM_ID in $env_file." >&2
        exit 1
    fi
    skip_done "VM $vm_id ($vm_name) already exists"
fi

# 설정값 확인
for n in "$vm_id" "$vm_cores" "$vm_memory" "$vm_disk"; do
    [[ "$n" =~ ^[0-9]+$ ]] || { log_console 'setup_vm_ubuntu_docker' "Invalid number in VM settings: $n" >&2; exit 1; }
done
pvesm status --storage "$vm_storage" >/dev/null 2>&1 || { log_console 'setup_vm_ubuntu_docker' "Storage not found: $vm_storage" >&2; exit 1; }
ip link show "$vm_bridge" >/dev/null 2>&1 || { log_console 'setup_vm_ubuntu_docker' "Bridge not found: $vm_bridge" >&2; exit 1; }
if [[ ! -s "$ssh_keys_file" ]]; then
    log_console 'setup_vm_ubuntu_docker' "SSH public key file is empty or missing: $ssh_keys_file (set VM_SSH_KEYS_FILE in $env_file)" >&2
    exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# SSH2 형식(---- BEGIN SSH2 PUBLIC KEY ----) 등 OpenSSH 한 줄 형식이 아닌 키는 VM에 들어가지 않으므로 공개키 줄만 골라 넘김
grep -E '^(ssh-|ecdsa-|sk-)' "$ssh_keys_file" > "$work/ssh_keys" || true
if [[ ! -s "$work/ssh_keys" ]]; then
    log_console 'setup_vm_ubuntu_docker' "No OpenSSH public key line in $ssh_keys_file (convert SSH2 keys with: ssh-keygen -i -f <file>)" >&2
    exit 1
fi

# 1. Ubuntu 공식 cloud 이미지 다운로드와 체크섬 확인
log_console 'setup_vm_ubuntu_docker' "[1/5] Downloading the Ubuntu 24.04 cloud image"
# 600MB cloud image: allow up to 30 minutes
curl -fL --retry 3 --max-time 1800 -o "$work/image.img" "$image_url"
expected="$(curl -fsSL --max-time 30 "$sums_url" | awk '$2 == "*noble-server-cloudimg-amd64.img" { print $1 }')"
actual="$(sha256sum "$work/image.img" | awk '{ print $1 }')"
if [[ -z "$expected" || "$expected" != "$actual" ]]; then
    log_console 'setup_vm_ubuntu_docker' "Checksum mismatch for the cloud image (expected ${expected:-none}, got $actual)" >&2
    exit 1
fi
log_console 'setup_vm_ubuntu_docker' "Checksum OK"

# 2. VM 생성, 이미지를 디스크로 가져와 크기 조정
log_console 'setup_vm_ubuntu_docker' "[2/5] Creating VM $vm_id ($vm_name)"
qm create "$vm_id" --name "$vm_name" --ostype l26 --cpu host \
    --cores "$vm_cores" --memory "$vm_memory" \
    --net0 "virtio,bridge=$vm_bridge" --scsihw virtio-scsi-pci --agent enabled=1
qm set "$vm_id" --scsi0 "$vm_storage:0,import-from=$work/image.img"
qm resize "$vm_id" scsi0 "${vm_disk}G"
qm set "$vm_id" --ide2 "$vm_storage:cloudinit" --boot order=scsi0 --serial0 socket --vga serial0

# 3. cloud-init: 계정, SSH 키, IP (공유기 DHCP)
log_console 'setup_vm_ubuntu_docker' "[3/5] Configuring cloud-init ($vm_user, DHCP)"
qm set "$vm_id" --ciuser "$vm_user" --sshkeys "$work/ssh_keys" --ipconfig0 ip=dhcp
# 콘솔 로그인용 비밀번호 (SSH는 키로만 접속, Proxmox가 해시로 저장)
if [[ -n "${VM_PASSWORD:-}" ]]; then
    qm set "$vm_id" --cipassword "$VM_PASSWORD"
fi

# 4. 첫 부팅 작업: guest agent 설치, 저장소 클론 후 VM의 setup_vm.sh 실행 (Docker·서비스 설치)
#    cloud 이미지의 기본 사용자는 비밀번호 없이 sudo가 되므로, 사용자로 sudo를 실행해 SUDO_USER가 그 사용자가 되게 함
log_console 'setup_vm_ubuntu_docker' "[4/5] Writing first boot tasks"
if [[ "$auto_setup" == yes ]]; then
    # snippets를 둘 수 있게 local 저장소의 content에 snippets 추가
    content="$(awk '/^[a-z]+: /{ s = ($2 == "'"$snippet_storage"'") } s && $1 == "content" { print $2 }' /etc/pve/storage.cfg)"
    if [[ ",$content," != *,snippets,* ]]; then
        pvesm set "$snippet_storage" --content "${content:+$content,}snippets"
    fi
    mkdir -p "$snippet_dir"
    cat > "$snippet_dir/$snippet_name" <<EOF
#cloud-config
package_update: true
packages:
  - qemu-guest-agent
  - git
runcmd:
  - systemctl enable --now qemu-guest-agent
  - sudo -u $vm_user -H git clone https://github.com/s1len7/silent_sdk.git /home/$vm_user/silent_sdk
  - sudo -u $vm_user -H sudo bash /home/$vm_user/silent_sdk/devices/b150m-am2/vm/ubuntu-docker/setup_vm.sh
EOF
    qm set "$vm_id" --cicustom "vendor=$snippet_storage:snippets/$snippet_name"
else
    log_console 'setup_vm_ubuntu_docker' "DOCKER_VM_AUTO_SETUP=$auto_setup, first boot tasks skipped"
fi

# 5. 시작 (부팅 시 자동 시작도 켬)
log_console 'setup_vm_ubuntu_docker' "[5/5] Starting VM $vm_id"
qm set "$vm_id" --onboot 1
qm start "$vm_id"

log_console 'setup_vm_ubuntu_docker' "VM $vm_id ($vm_name) started. First boot takes several minutes."
echo "Console: qm terminal $vm_id (exit with Ctrl+O). After first boot, Metabase is at http://$vm_name.local:3000 (see vm/ubuntu-docker/README.md)."
