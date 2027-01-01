> 이 파일의 규칙은 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (공통 규칙도 함께 읽고 따를 것)

## b150m-am2 전용

- 대상: ASUS B150M-A/M.2 (Core i5-7600, RAM 16GB, SSD 256GB, x86_64). 호스트는 Proxmox VE 9(Debian 13), 게스트는 Ubuntu Server 24.04 LTS VM(`ubuntu-server`: OpenClaw, `ubuntu-docker`: Docker 서비스).
- 에이전트 격리: **OpenClaw는 LXC가 아닌 VM**, **Docker 서비스는 `ubuntu-docker` VM**에서만 실행한다.
- 데스크탑 없는 서버이므로 GUI·autostart 대신 systemd 서비스로 구성한다.
- 온보드 LAN(Realtek RTL8111H, `r8169`)은 Proxmox 커널 업데이트 후 끊김 보고가 있어 네트워크 변경 시 주의한다.
- OpenClaw는 [공식 문서](https://docs.openclaw.ai/install)를 우선 따르며, Gateway는 랜 바인딩(`gateway.bind=lan`) + 인증 필수(리버스 프록시 시 `gateway.trustedProxies`에 프록시 IP만, `gateway.publicOrigin`은 외부 https — [Trusted proxy 문서](https://docs.openclaw.ai/gateway/trusted-proxy-auth)). API 키·토큰은 `.env`(git 무시)에 둔다.
- **호스트/VM 분리**: 호스트 진입점 `setup_host.sh` + 모듈 `scripts/host/setup_<기능>.sh` + `scripts/lib.sh`, VM 진입점 `vm/<VM 이름>/setup_vm.sh` + 모듈 `vm/<VM 이름>/scripts/setup_<기능>.sh` + `vm/<VM 이름>/scripts/lib.sh`. 각 스크립트 주석에 실행 위치를 명시한다.
- Proxmox 호스트는 sudo 없이 root로 실행하므로 호스트 모듈은 `$SUDO_USER`·`sudo`에 의존하지 않는다.
- 그 밖의 공통 bash 모듈 형식은 [device-and-setup.md § Linux/bash 공통 모듈 규칙](../../docs/agent/rules/device-and-setup.md#4-전체-셋업-공통-동작-및-readme-형식)을 따른다 (`### <기능> (호스트|VM)`).
