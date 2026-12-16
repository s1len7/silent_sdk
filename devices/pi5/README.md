# pi5

> 사용 중단: 장비를 처분해 더 이상 사용하지 않습니다. 참고용으로만 남겨 둡니다.

- 제조사: [Raspberry Pi Ltd](https://www.raspberrypi.com/)
- 모델명: [Raspberry Pi 5](https://www.raspberrypi.com/products/raspberry-pi-5/), RAM 8GB 모델
  - [제품 사양서(Product Brief)](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-product-brief.pdf)
- 지원OS: Raspberry Pi OS Desktop 64-bit (Trixie)
- 작성 원칙: [AGENTS.md](AGENTS.md) 참고 (공통 규칙은 [상위 AGENTS.md](../../AGENTS.md))

| 항목 | 사양 |
| --- | --- |
| SoC | Broadcom BCM2712, Cortex-A76 4코어 64-bit, 2.4GHz |
| RAM | LPDDR4X 8GB |
| 저장장치 | microSD |
| AI 가속기 | Hailo-8 (PCIe) |
| 무선 | Wi-Fi 802.11ac (2.4/5GHz), Bluetooth 5.0 BLE |
| 포트 | USB 3.0 x2, USB 2.0 x2, 기가비트 LAN, micro HDMI x2 (최대 4Kp60), MIPI 카메라/디스플레이 x2, PCIe 2.0 x1 |
| GPIO | 40핀 헤더 |
| 전원 | USB-C 5V 5A (USB PD) |


## 기능

- 전체 Setup: Raspberry Pi OS Desktop 64-bit 클린설치 직후 이 한 줄만 실행 ([setup.sh](setup.sh)). 파일 없이 실행하면 git을 설치하고 저장소를 받은 뒤(이미 받았으면 `git pull`) 그 안의 `setup.sh`로 전체 설치:

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/pi5/setup.sh | sudo bash
```

- 이미 클론되어 있으면: `sudo bash ~/silent_sdk/devices/pi5/setup.sh` (`setup.sh`의 `modules` 목록 순서대로 실행)
- 개별 기능만 설치: 이 폴더(`~/silent_sdk/devices/pi5`)에서 `sudo bash scripts/setup_<기능>.sh`
- 실패한 모듈이 있어도 나머지 모듈은 계속 진행하고, 끝에 모듈별 결과(OK/SKIP/FAIL) 요약을 보여줌
- 다시 실행: 같은 명령을 다시 실행하면 이미 설정된 모듈은 SKIP하고, 실패했거나 안 된 모듈만 다시 진행함 (모듈별 확인 기준은 아래 각 기능의 "다시 실행 시" 참고)
- 로그: `~/silent_sdk/logs/pi5-<시각>/setup.log`


### 부팅 완료 비프음

- Setup: [../pi4-display/scripts/setup_boot_beep.sh](../pi4-display/scripts/setup_boot_beep.sh) (라즈베리파이 공통 모듈, 설명은 [pi4-display README](../pi4-display/README.md#부팅-완료-비프음) 참고)
  - 다시 실행 시: 서비스 파일·실행 파일(`/usr/local/bin/boot-beep`)이 같고, 소리 파일과 설정 파일이 있고, 서비스가 등록돼 있으면 건너뜀 (테스트 비프음도 울리지 않음)
  - 개별 실행: 이 폴더에서 `sudo bash ../pi4-display/scripts/setup_boot_beep.sh`
- 능동 부저(High level trigger 모듈) 배선: I/O - 18번(GPIO24), VCC - 2번(5V), GND - 20번


### SFTP 활성화

- Setup: [../pi4-display/scripts/setup_sftp.sh](../pi4-display/scripts/setup_sftp.sh) (라즈베리파이 공통 모듈, 설명은 [pi4-display README](../pi4-display/README.md#sftp-활성화) 참고)
  - 다시 실행 시: ssh 서비스가 등록돼 있고 실행 중이면 건너뜀
  - 개별 실행: 이 폴더에서 `sudo bash ../pi4-display/scripts/setup_sftp.sh`


### 한글 폰트

- Setup: [../pi4-display/scripts/setup_korean_font.sh](../pi4-display/scripts/setup_korean_font.sh) (라즈베리파이 공통 모듈, 설명은 [pi4-display README](../pi4-display/README.md#한글-폰트) 참고)
  - 다시 실행 시: `fonts-nanum`, `fonts-nanum-extra` 패키지가 설치돼 있고 `fc-list`에 나눔고딕(NanumGothic)이 보이면 건너뜀
  - 개별 실행: 이 폴더에서 `sudo bash ../pi4-display/scripts/setup_korean_font.sh`


### 한글 입력

- Setup: [../pi4-display/scripts/setup_korean_input.sh](../pi4-display/scripts/setup_korean_input.sh) (라즈베리파이 공통 모듈, 설명은 [pi4-display README](../pi4-display/README.md#한글-입력) 참고)
  - 다시 실행 시: 패키지가 설치돼 있고, `~/.xinputrc`가 fcitx5를 고르고, `~/.config/fcitx5/profile`에 `hangul`이, `~/.config/fcitx5/config`에 전환 키가 모두 있으면 건너뜀
  - 개별 실행: 이 폴더에서 `sudo bash ../pi4-display/scripts/setup_korean_input.sh`


### VS Code

- Setup: [scripts/setup_vscode.sh](scripts/setup_vscode.sh) (Raspberry Pi OS 저장소의 `code` 패키지 설치)
  - 다시 실행 시: `code` 패키지가 설치돼 있으면 건너뜀
- 업데이트는 apt로 받음 (`sudo apt update && sudo apt upgrade`)


### VS Code 자동실행

- Setup: [scripts/setup_vscode_autostart.sh](scripts/setup_vscode_autostart.sh) (VS Code 설치 후 실행)
  - 다시 실행 시: `code` 패키지가 설치돼 있고 자동실행 파일이 저장소와 같으면 건너뜀
- `~/.config/autostart/code.desktop` 설정 파일로 로그인 시 자동실행


### 런처 전원 끄기 아이콘

- Setup: [../pi4-display/scripts/setup_shutdown_shortcut.sh](../pi4-display/scripts/setup_shutdown_shortcut.sh) (라즈베리파이 공통 모듈, 작업표시줄에 `pishutdown` 아이콘 추가. 설명은 [pi4-display README](../pi4-display/README.md#런처-전원-끄기-아이콘) 참고)
  - 다시 실행 시: `launchers` 목록에 항목이 있고 찾을 수 있는 `pishutdown.desktop` 파일이 있으면 건너뜀
  - 개별 실행: 이 폴더에서 `sudo bash ../pi4-display/scripts/setup_shutdown_shortcut.sh`


### OpenCode CLI

- Setup: [../pi4-display/scripts/setup_opencode.sh](../pi4-display/scripts/setup_opencode.sh) (라즈베리파이 공통 모듈, 설명은 [pi4-display README](../pi4-display/README.md#opencode-cli) 참고)
  - 다시 실행 시: `~/.local/bin/opencode`가 있고 실행되면 건너뜀
  - 개별 실행: 이 폴더에서 `sudo bash ../pi4-display/scripts/setup_opencode.sh`


### Kilo CLI

- Setup: [../pi4-display/scripts/setup_kilo_cli.sh](../pi4-display/scripts/setup_kilo_cli.sh) (라즈베리파이 공통 모듈, [Kilo Code CLI](https://kilo.ai/docs/code-with-ai/platforms/cli)를 npm `@kilocode/cli` 최신으로 설치하고 `~/.local/bin/kilo`로 링크. OpenCode 단계에서 설치한 Node.js·npm 사용)
  - 다시 실행 시: `~/.local/bin/kilo`가 있고 실행되면 건너뜀
  - 개별 실행: 이 폴더에서 `sudo bash ../pi4-display/scripts/setup_kilo_cli.sh`
- 로그인·API 키는 설정하지 않음. 첫 실행에서 `/connect`로 계정 또는 모델 제공자를 연결
- 업데이트 (sudo 불필요):

```bash
npm install -g --prefix ~/.local @kilocode/cli@latest
```


### docker

- Setup: [../pi4-display/scripts/setup_docker.sh](../pi4-display/scripts/setup_docker.sh) (라즈베리파이 공통 모듈, Raspberry Pi OS 저장소의 `docker.io`·`docker-compose` 설치, 사용자를 `docker` 그룹에 추가, Portainer Agent(포트 9001) 실행. 설명은 [pi4-display README](../pi4-display/README.md#docker) 참고)
  - 다시 실행 시: 패키지, docker 그룹, 같은 버전의 Portainer Agent 실행이 모두 확인되면 건너뜀
  - 개별 실행: 이 폴더에서 `sudo bash ../pi4-display/scripts/setup_docker.sh`
- 설치 후 다시 로그인해야 sudo 없이 `docker` 명령을 쓸 수 있음


### Tailscale

- Setup: [scripts/setup_tailscale.sh](scripts/setup_tailscale.sh) (공식 apt 저장소 `pkgs.tailscale.com` 등록 후 `tailscale` 설치, `tailscaled` 서비스 실행, tailnet 로그인)
  - 다시 실행 시: `tailscale` 패키지가 설치돼 있고, `tailscaled`가 실행 중이고, 로그인돼 있으면 건너뜀
- 로그인: `.env`의 `TS_AUTHKEY`가 있으면 그 키로 자동 로그인, 없으면 터미널에 뜬 URL을 브라우저에서 열어 로그인
  - 키 설정: `.env.example`을 `.env`로 복사해 `TS_AUTHKEY`를 채움 (키는 Tailscale 관리 페이지 Settings → Keys에서 만듦)
  - 키도 터미널도 없으면 로그인만 건너뜀 (SKIP). 나중에 `sudo tailscale up`으로 로그인
- 업데이트는 apt로 받음 (`sudo apt update && sudo apt upgrade`)


## 반납 전 정리 (Cleanup)

- [../pi4-display/scripts/cleanup.sh](../pi4-display/scripts/cleanup.sh) (라즈베리파이 공통 모듈, 설명은 [pi4-display README](../pi4-display/README.md#반납-전-정리-cleanup) 참고)
- 실행: `sudo bash ~/silent_sdk/devices/pi4-display/scripts/cleanup.sh` (`--dry-run`, `--force`)
- 저장소 데이터를 쓰는 Docker 컨테이너(OpenClaw, Portainer 등)가 있으면 먼저 중지할 것
