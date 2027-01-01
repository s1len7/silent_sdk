# host

`b150m-am2` Proxmox VE 9 호스트에서 root로 실행하는 설치 모듈 5개다 — Proxmox 저장소([setup_pve_repo.sh](setup_pve_repo.sh)), Wi-Fi([setup_wifi.sh](setup_wifi.sh)), Tailscale([setup_tailscale.sh](setup_tailscale.sh)), OpenClaw용 Ubuntu VM 생성([setup_vm_ubuntu_server.sh](setup_vm_ubuntu_server.sh)), Docker VM 생성([setup_vm_ubuntu_docker.sh](setup_vm_ubuntu_docker.sh)). 각 모듈의 기능·`다시 실행 시` 기준은 [상위 README](../../README.md)의 `## 기능`에 있고, 공통 함수는 [../lib.sh](../lib.sh)를 source한다.
