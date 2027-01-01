# ubuntu-server

- 호스트: [b150m-am2](../../README.md) (Proxmox VE 9)의 VM
- 지원OS: [Ubuntu Server 24.04 LTS](https://ubuntu.com/server) (공식 cloud 이미지)
- 용도: [OpenClaw](https://docs.openclaw.ai/install) 서버
- 작성 원칙: [장비 AGENTS.md](../../AGENTS.md) 참고 (공통 규칙은 [상위 AGENTS.md](../../../../AGENTS.md))

| 항목 | 사양 |
| --- | --- |
| VM 번호 | 100 |
| CPU | 2코어 (host 타입) |
| RAM | 2048MB |
| 디스크 | 32GB (local-lvm) |
| 네트워크 | vmbr0 (유선 브리지), DHCP (현재 192.168.0.19) |
| 계정 | silent (SSH 키 로그인, 비밀번호 없이 sudo) |


## 기능

- 전체 Setup: 호스트의 [Ubuntu VM 생성](../../README.md#ubuntu-vm-생성-호스트)으로 만든 VM은 첫 부팅 때 [setup_vm.sh](setup_vm.sh)가 자동으로 실행됨. 직접 실행하려면 VM 안에서:

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/b150m-am2/vm/ubuntu-server/setup_vm.sh | sudo bash
```

- 이미 클론되어 있으면: `sudo bash ~/silent_sdk/devices/b150m-am2/vm/ubuntu-server/setup_vm.sh`
- 파일 없이 실행하면 git을 설치하고 저장소를 받은 뒤(이미 받았으면 `git pull`) 그 안의 `setup_vm.sh`를 실행함
- 다시 실행: 같은 명령을 다시 실행하면 이미 설정된 모듈은 SKIP하고, 실패했거나 안 된 모듈만 다시 진행함
- 로그: `~/silent_sdk/logs/b150m-am2-ubuntu-server-<시각>/setup.log`
- 모듈별 자세한 설명은 [장비 README](../../README.md)의 `(VM)` 기능 참고


### OpenClaw

- Setup: [scripts/setup_openclaw.sh](scripts/setup_openclaw.sh) (공식 설치 스크립트로 설치, Gateway가 부팅 시 실행되도록 linger 켬)
  - 다시 실행 시: 사용자에게 `openclaw` 명령이 있고 systemd linger가 켜져 있으면 건너뜀
- 업데이트: `npm i -g openclaw@latest` (sudo 없이)


### OpenClaw 온보딩

- Setup: [scripts/setup_openclaw_onboard.sh](scripts/setup_openclaw_onboard.sh) (Gateway 서비스 등록, 기본 모델 `openrouter/openrouter/free`)
  - 다시 실행 시: Gateway 서비스 파일이 있고, 랜 공개(`gateway.bind=lan`)이고, 기본 모델이 OpenRouter 무료 라우터이고, `.env`에 값이 있으면 OpenRouter·Gemini 키·리버스 프록시 설정도 돼 있을 때 건너뜀
- 설정: `.env` ([.env.example](.env.example) 참고, git에 올라가지 않음)
  - `OPENROUTER_API_KEY`: OpenRouter API 키
  - `GEMINI_API_KEY`: Gemini API 키 (비우면 Gemini 연결 안 함, `google/*` 모델을 고를 수 있게 됨)
  - `OPENCLAW_TRUSTED_PROXY`, `OPENCLAW_PUBLIC_ORIGIN`: 리버스 프록시 IP와 외부 https 주소 (프록시로 `wss://` 주소를 쓸 때만)
- Gateway는 랜에 열려 있음 (`ws://192.168.0.19:18789`, token 인증)
- 데스크탑 OpenClaw 트레이 앱 연결: 새 연결에 Gateway URL과 공유 토큰을 넣음
  - Gateway URL: 리버스 프록시를 쓰면 `wss://<OPENCLAW_PUBLIC_ORIGIN의 호스트>`, 아니면 `ws://192.168.0.19:18789`
  - 공유 토큰 확인 (`openclaw config get`은 값을 가려서 보여 주므로 설정 파일에서 읽음):

```bash
ssh silent@192.168.0.19 "python3 -c \"import json,os;print(json.load(open(os.path.expanduser('~/.openclaw/openclaw.json')))['gateway']['auth']['token'])\""
```

  - 연결 후 승인 대기가 뜨면 VM에서 `openclaw devices list` → `openclaw devices approve <요청 ID>`


### OpenClaw 텔레그램

- Setup: [scripts/setup_openclaw_telegram.sh](scripts/setup_openclaw_telegram.sh) (텔레그램 봇으로 OpenClaw와 대화, 허용 ID 한 명만, 그룹 대화 꺼짐)
  - 다시 실행 시: `.env`에 봇 토큰·허용 ID가 없거나, 토큰 파일과 채널 설정이 같으면 건너뜀
- 설정: `.env`의 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOW_FROM` ([.env.example](.env.example) 참고)
- 상태 확인: `openclaw channels status`


### Tailscale

- [Tailscale](https://tailscale.com) 클라이언트 설치와 tailnet 로그인 ([GitHub](https://github.com/tailscale/tailscale), 라이선스 BSD-3-Clause)
- Setup: [scripts/setup_tailscale.sh](scripts/setup_tailscale.sh) (공식 apt 저장소 `pkgs.tailscale.com` 등록 후 `tailscale` 설치, `tailscaled` 서비스 실행, 로그인)
  - 다시 실행 시: `tailscale` 패키지가 설치돼 있고 `tailscaled`가 실행 중이고 로그인돼 있으면 건너뜀 (`SKIP_EXIT=3`)
- 로그인: `vm/ubuntu-server/.env`의 `TS_AUTHKEY`가 있으면 그 키로 자동 로그인, 없으면 터미널에 뜬 URL을 브라우저에서 열어 로그인 ([.env.example](.env.example) 참고)
  - 키도 터미널도 없으면 로그인만 건너뜀 (SKIP). 나중에 `sudo tailscale up`으로 로그인
- 업데이트는 apt로 받음 (`sudo apt update && sudo apt upgrade`)


## TODO

- [ ] VM 이름을 `ubuntu-server`에서 `ubuntu-openclaw`로 바꾸기 (Docker VM `ubuntu-docker`와 이름 규칙을 맞춤). b150m-am2를 켜고 [ubuntu-docker](../ubuntu-docker/README.md#todo)를 시험할 때 한 번에 할 것
  - [ ] 저장소: 이 폴더 `vm/ubuntu-server/` → `vm/ubuntu-openclaw/`, 호스트 스크립트 `setup_vm_ubuntu_server.sh` → `setup_vm_ubuntu_openclaw.sh`, 문서·curl 한 줄 명령의 경로 (`devices/desktop/.env.example`의 안내 한 줄은 다른 장비 폴더라 사용자 확인 후)
  - [ ] VM 안: git에 없는 `vm/ubuntu-server/.env`(OpenRouter 키, 텔레그램 토큰)를 새 폴더로 옮긴 뒤 `git pull` (안 옮기면 다시 실행할 때 키 설정이 빠짐)
  - [ ] Proxmox: `qm set 100 --name ubuntu-openclaw` 또는 `.env`에 `VM_NAME=ubuntu-server` (이름이 다르면 호스트 Setup이 "다른 이름으로 이미 있음"으로 실패함)
    - 이름을 바꾸면 VM 호스트 이름도 바뀌므로, cloud-init이 첫 부팅 작업을 다시 하거나 SSH 호스트 키를 새로 만드는지 확인할 것 (미확인)
