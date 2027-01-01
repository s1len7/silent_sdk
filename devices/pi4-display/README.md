# pi4-display

- 제조사: [Raspberry Pi Ltd](https://www.raspberrypi.com/)
- 모델명: [Raspberry Pi 4 Model B](https://www.raspberrypi.com/products/raspberry-pi-4-model-b/), RAM 8GB 모델
  - [제품 사양서(Product Brief)](https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-product-brief.pdf)
- OS 설치 후 기본 셋팅 자동화
- 지원OS: Raspberry Pi OS Trixie 이상
- 작성 원칙: [AGENTS.md](AGENTS.md) 참고 (공통 규칙은 [상위 AGENTS.md](../../AGENTS.md))

| 항목 | 사양 |
| --- | --- |
| SoC | Broadcom BCM2711, Cortex-A72 4코어 64-bit, 1.8GHz |
| RAM | LPDDR4 8GB |
| 저장장치 | microSD |
| 무선 | Wi-Fi 802.11ac (2.4/5GHz), Bluetooth 5.0 BLE |
| 포트 | USB 3.0 x2, USB 2.0 x2, 기가비트 LAN, micro HDMI x2 (최대 4Kp60), MIPI DSI, MIPI CSI, 오디오/컴포지트 |
| GPIO | 40핀 헤더 |
| 디스플레이 | [Raspberry Pi 7인치 터치 디스플레이](https://www.raspberrypi.com/products/raspberry-pi-touch-display/) 800×480 (24-bit RGB), 유효 영역 154.08 × 85.92mm, 밝기 250cd/m², 명암비 500, 외형 192.96 × 110.76mm |
| 터치 | 정전식 멀티터치 최대 10점 (온스크린 키보드 지원) |
| 디스플레이 연결 | DSI (15-way FFC) + GPIO 헤더로 전원 공급 (별도 전원 불필요, 최대 밝기에서 5V 200mA) |
| 전원 | USB-C 5V 3A 이상 (GPIO 5V, PoE HAT도 가능) |
| 동작 온도 | 0~50°C (디스플레이는 -20~+70°C) |


## 기능

- 전체 Setup: 순정 OS 클린설치 직후 이 한 줄만 실행 ([setup.sh](setup.sh)). 파일 없이 실행하면 git을 설치하고 저장소를 받은 뒤(이미 받았으면 `git pull`) 그 안의 `setup.sh`로 전체 설치:

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/pi4-display/setup.sh | sudo bash
```

- 이미 클론되어 있으면: `sudo bash ~/silent_sdk/devices/pi4-display/setup.sh` (`setup.sh`의 `modules` 목록 순서대로 실행)
- 개별 기능만 설치: 이 폴더(`~/silent_sdk/devices/pi4-display`)에서 `sudo bash scripts/setup_<기능>.sh`
- 실패한 모듈이 있어도 나머지 모듈은 계속 진행하고, 끝에 모듈별 결과(OK/SKIP/FAIL) 요약을 보여줌
- 다시 실행: 같은 명령을 다시 실행하면 이미 설정된 모듈은 SKIP하고, 실패했거나 안 된 모듈만 다시 진행함 (모듈별 확인 기준은 아래 각 기능의 "다시 실행 시" 참고)
- 로그: `~/silent_sdk/logs/pi4-display-<시각>/setup.log`


### 전원 끄기 버튼

- Setup: [scripts/setup_power_button.sh](scripts/setup_power_button.sh) (적용하려면 재부팅 필요)
  - 다시 실행 시: `config.txt`에 같은 줄이 있으면 건너뜀
- 일반 데스크탑 PC처럼 버튼으로 전원을 끔
- `/boot/firmware/config.txt`에 아래 줄을 추가함. 이미 있으면 추가하지 않음
- 배선: 37번 핀(GPIO26) - 버튼 - 39번 핀(GND)
```ini
dtoverlay=gpio-shutdown,gpio_pin=26
```


### 부팅 완료 비프음

- Setup: [scripts/setup_boot_beep.sh](scripts/setup_boot_beep.sh)
  - 다시 실행 시: 서비스 파일·실행 파일(`/usr/local/bin/boot-beep`)이 같고, 소리 파일과 설정 파일이 있고, 서비스가 등록돼 있으면 건너뜀 (테스트 비프음도 울리지 않음)
- 능동 부저(High level trigger 모듈) 배선: I/O - 18번(GPIO24), VCC - 2번(5V), GND - 20번
- 부팅 때마다 소리를 낼 수 있는 출력을 찾아 사운드로 울리고, 없으면 부저로 울림 (순서: USB 사운드 → 오디오를 받는 HDMI 모니터 → 3.5mm 단자 → 부저)
  - 3.5mm 단자는 스피커가 꽂혔는지 알 수 없어서 `/etc/default/boot-beep`의 `BOOT_BEEP_ANALOG=yes`일 때만 씀 (Pi 5에는 단자 없음)
  - 사운드 재생에 실패해도 부저로 울림. 어느 쪽으로 울렸는지: `journalctl -u boot-beep`
  - 바로 시험: `sudo /usr/local/bin/boot-beep`


### SFTP 활성화

- Setup: [scripts/setup_sftp.sh](scripts/setup_sftp.sh)
  - 다시 실행 시: ssh 서비스가 등록돼 있고 실행 중이면 건너뜀

수동 설정 방법:
- 터미널에서 `sudo raspi-config` 실행
- 메뉴: Interface Options → SSH 선택
- SSH 서버를 켤지 묻는 질문에 Yes(Enable) 선택 후 종료
- 서비스 시작:
```bash
sudo systemctl enable ssh
sudo systemctl start ssh
```

- 클라이언트 연결: FileZilla 같은 프로그램에서 호스트(`sftp://라즈베리파이_IP`), 사용자명, 비밀번호, 포트(22)를 입력해 접속


### 한글 폰트

- Setup: [scripts/setup_korean_font.sh](scripts/setup_korean_font.sh) (나눔 폰트 `fonts-nanum`, `fonts-nanum-extra` 설치로 한글 깨짐 해결)
  - 다시 실행 시: `fonts-nanum`, `fonts-nanum-extra` 패키지가 설치돼 있고 `fc-list`에 나눔고딕(NanumGothic)이 보이면 건너뜀
- Raspberry Pi OS에는 한글 폰트가 없어 화면·브라우저의 한글이 네모(□)로 보임
- 설치 후 열려 있던 프로그램(브라우저 등)은 다시 실행해야 적용됨
- 폰트 라이선스: [SIL Open Font License 1.1](https://openfontlicense.org/) (설치 후 `/usr/share/doc/fonts-nanum/copyright`에서 확인 가능)


### 한글 입력

- Setup: [scripts/setup_korean_input.sh](scripts/setup_korean_input.sh) (`fcitx5-hangul` 설치, im-config로 fcitx5 선택, 입력기 목록에 한글 추가, 한/영 전환 키 설정)
  - 다시 실행 시: 패키지가 설치돼 있고, `~/.xinputrc`가 fcitx5를 고르고, `~/.config/fcitx5/profile`에 `hangul`이, `~/.config/fcitx5/config`에 전환 키가 모두 있으면 건너뜀
- 한/영 전환: 한/영 키, `Shift+Space`, `Ctrl+Space`
- 기존 `profile`(입력기 목록)은 키보드 배열 + 한글 한 그룹으로 바꾸고, 바꾸기 전 파일은 `.bak`으로 남김
- fcitx5가 실행 중이면 끄고 다시 실행함. 열려 있던 프로그램은 다시 실행해야 한글이 입력됨
- 라이선스: fcitx5·fcitx5-hangul LGPL-2.1+, im-config GPL-2+ (설치 후 `/usr/share/doc/<패키지>/copyright`에서 확인 가능)


### OpenCode CLI

- Setup: [scripts/setup_opencode.sh](scripts/setup_opencode.sh) (공식 설치 스크립트로 OpenCode v2를 사용자 `~/.opencode/bin`에 설치하고 `~/.local/bin/opencode`로 링크. Node.js 불필요)
  - 다시 실행 시: v2 실행 파일이 있고 실행되면 건너뜀
- `~/.local/bin`이 처음 생긴 경우 다시 로그인해야 `opencode` 명령이 PATH에 들어감
- 업데이트 (sudo 불필요):

```bash
curl -fsSL https://opencode.ai/v2/install | bash
```


### 화면보호기 / 화면 끄기

- Setup: [scripts/setup_screen_blanking.sh](scripts/setup_screen_blanking.sh)
  - 다시 실행 시: 같은 설정의 swayidle 줄이 하나만 있으면 건너뜀


### htop 자동실행

- Setup: [scripts/setup_htop_autostart.sh](scripts/setup_htop_autostart.sh)
  - 다시 실행 시: htop이 설치돼 있고 자동실행 파일이 저장소와 같으면 건너뜀
- `~/.config/autostart/htop.desktop` 설정 파일로 부팅 시 자동실행


### 런처 전원 끄기 아이콘

- Setup: [scripts/setup_shutdown_shortcut.sh](scripts/setup_shutdown_shortcut.sh)
  - 다시 실행 시: `launchers` 목록에 항목이 있고 찾을 수 있는 `pishutdown.desktop` 파일이 있으면 건너뜀
- 작업표시줄(패널)에 전원 끄기 아이콘을 추가함. 아이콘을 터치하면 라즈베리파이 아이콘 → Shutdown과 마찬가지로 Shutdown Options 창(재부팅 / 게시 중지 / 로그아웃)이 열리고, 창에서 다시 눌러야 실제로 꺼짐
- Trixie Shutdown 메뉴와 같은 프로그램(`pishutdown`)을 실행함. `pishutdown`이 설치돼 있지 않으면 apt로 설치함
- 적용 방법: `~/.config/wf-panel-pi/wf-panel-pi.ini`의 `[panel]` `launchers=` 목록 끝에 `pishutdown`을 추가함. 사용자 파일이 없으면 시스템 기본 파일(`/etc/xdg/wf-panel-pi/wf-panel-pi.ini`)에서 시작
- 시스템 어디에도 `pishutdown.desktop`이 없으면 `~/.local/share/applications/pishutdown.desktop`을 새로 만듦
- 아이콘이 바로 나오지 않으면 다시 로그인


### toggle_rotate

- Setup: [scripts/setup_auto_rotate.sh](scripts/setup_auto_rotate.sh)
  - 다시 실행 시: 패키지가 설치돼 있고 설치된 파일이 저장소와 같으면 건너뜀

라즈베리파이 OS에서 화면과 터치를 180도 회전하는 프로그램

요구사항:
1. Trixie, labwc에서 동작
2. DSI-1에만 적용
3. 실행할 때마다 기본 → 180도 → 기본으로 번갈아 회전
4. 화면과 터치 좌표가 함께 회전
5. 최종 결과물은 Python 프로그램 (테스트는 셸에서 해도 됨)

수동 설치/실행:
```bash
sudo apt install wlr-randr
python3 toggle_rotate/toggle_rotate.py
```


#### 라즈베리파이4 + 7인치 공식 디스플레이 자동회전

- 목표: 화면을 뒤집으면 화면과 터치가 자동으로 180도 회전
- 센서: SW-520D, SIGNAL - 17번 핀

| orientation | 화면 상단 | 회전 |
|---|---|---|
| 0 | 위 | 0도 |
| 1 | 아래 | 180도 |

설치 위치:
- `~/toggle_rotate/auto_rotate.py`
- `~/.config/autostart/auto_rotate.desktop`


### shairport-sync

- Setup: [scripts/setup_shairport_sync.sh](scripts/setup_shairport_sync.sh)
  - 다시 실행 시: 패키지가 설치돼 있으면 건너뜀

`sudo apt install shairport-sync`
- 설치하면 재부팅 시 자동실행됨


### uxplay

- Setup: [scripts/setup_uxplay.sh](scripts/setup_uxplay.sh)
  - 다시 실행 시: uxplay가 설치돼 있고 자동실행 파일이 저장소와 같으면 건너뜀

`sudo apt install uxplay`
- `~/.config/autostart/uxplay.desktop` 설정 파일로 자동실행


### bluetooth-speaker-bridge

- Setup: [scripts/setup_bluetooth_speaker_bridge.sh](scripts/setup_bluetooth_speaker_bridge.sh)
  - 다시 실행 시: `gmediarender` 패키지와 서비스 파일이 있으면 건너뜀

블루투스 스피커(기가지니 등)를 DLNA 렌더러로 노출해 Home Assistant `dlna_dmr` 통합이 `media_player`로 자동 발견하게 함. 부팅 시 rfkill 블루투스 차단을 풀고, 스피커 연결이 끊기면 30초 간격으로 재연결함.

- 스피커 MAC: `~/.config/bluetooth-speaker-bridge/env`의 `BT_SPEAKER_MAC`에 지정 (페어링은 최초 1회 수동)
- 렌더러 이름: 같은 파일의 `DLNA_RENDERER_NAME`
- 참고: [Bluetooth Audio Bridge](https://github.com/dcybeldesign/ha-mpd-bluetooth-bridge) (HAOS 애드온이라 pi 단독 구성에는 같은 방식의 DLNA 렌더러만 가져옴)


### docker

- Setup: [scripts/setup_docker.sh](scripts/setup_docker.sh)
  - 다시 실행 시: Docker 공식 패키지, 공식 apt 저장소 등록, docker 그룹, docker 서비스 실행, 같은 버전의 Portainer Agent 실행이 모두 확인되고 충돌 패키지가 없으면 건너뜀
- Docker 공식 apt 저장소(Debian 방식)에서 `docker-ce`, `docker-ce-cli`, `containerd.io`, `docker-buildx-plugin`, `docker-compose-plugin`을 설치하고, sudo 없이 쓰도록 사용자를 docker 그룹에 추가함 (다시 로그인 후 적용). Raspberry Pi OS는 [Docker 공식 문서](https://docs.docker.com/engine/install/debian/)가 64-bit는 Debian 설치 안내를, 32-bit는 Debian armhf 패키지를 쓰라고 함. 설치 후 hello-world 컨테이너로 동작을 확인함
- 기존 `docker.io`, `docker-compose` 같은 배포판 패키지가 있으면 공식 문서대로 제거하고 전환함. `/var/lib/docker`의 이미지·컨테이너·볼륨은 지우지 않지만 전환 중 실행 중인 컨테이너는 멈추고, restart 정책이 있는 컨테이너만 Docker 재시작 때 함께 다시 시작됨


#### portainer

- Setup: [scripts/setup_docker.sh](scripts/setup_docker.sh) (docker 설치에 포함)

```bash
docker run -d \
  -p 9001:9001 \
  --name portainer_agent \
  --restart=always \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v /var/lib/docker/volumes:/var/lib/docker/volumes \
  -v /:/host \
  portainer/agent:2.39.4
```


#### dozzle

- Setup: [scripts/setup_dozzle.sh](scripts/setup_dozzle.sh)
  - 다시 실행 시: 컨테이너가 실행 중이고 `/data`가 `docker/dozzle/data` 폴더에 바인드돼 있으면 건너뜀. 마운트가 다르면 컨테이너를 다시 만들어 적용
- 로그·설정이 `~/silent_sdk/devices/pi4-display/docker/dozzle/data`(`docker/dozzle/data`) 폴더에 저장됨 (docker-compose.yml `volumes`의 `./data:/data`, compose 파일 위치 기준 상대 경로)

<!-- portainer > docker-compose.yml -->
compose 파일: `docker/dozzle/docker-compose.yml`


#### Magic Mirror & MMPM

- Setup: [scripts/setup_magic_mirror.sh](scripts/setup_magic_mirror.sh)
  - 다시 실행 시: `.env`, 전원 polkit 규칙(`/etc/polkit-1/rules.d/50-magicmirror-power.rules`), 실행 중인 컨테이너가 모두 있으면 건너뜀 (위치를 다시 묻지 않음)
  - 웹 리모컨(`http://<장비 이름>.local:8080/remote.html`)과 화면 관리자 페이지(QR 버튼)의 전원 끄기·재부팅 버튼을 위해, 장비 사용자가 인증 없이 전원을 끄고 재부팅할 수 있는 polkit 규칙을 설치함 (집 안 네트워크에서 리모컨에 접속할 수 있으면 누구나 장비를 끌 수 있음)
  - 날씨 위치(`MM_LAT`, `MM_LON`)는 `docker/magic_mirror/.env`에서 읽음. 없으면 실행 중에 1) 공인 IP로 위치 추정(기본값, [ipinfo.io](https://ipinfo.io) 사용) 2) 좌표 직접 입력 3) 건너뛰기 중에서 선택 (직접 만들려면 `.env.example`을 `.env`로 복사해 채움)

- MMPM 웹 UI: `http://<장비 주소>:7890` (로그 뷰어는 6789, MM 상태 표시와 모듈 표시/숨김은 8907 포트를 함께 사용)
  - MMPM 이미지에 `docker` 명령이 없어 UI의 MagicMirror 시작/중지/재시작은 동작하지 않음. 장비에서 `docker compose -f docker/magic_mirror/docker-compose.yml restart magicmirror`로 함
- 업스트림 PR이 병합될 때까지 fork 브랜치로 바꿔 쓰는 모듈 (`data/modules/<모듈>`에서 `git remote add fork <fork 주소>` → `git fetch fork` → `git checkout -B <브랜치> --track fork/<브랜치>`, 병합되면 `git checkout master && git pull`로 되돌림)

| 모듈 | fork 브랜치 | 이유 | 업스트림 PR |
| --- | --- | --- | --- |
| MMM-mmpm | [s1len7/MMM-mmpm](https://github.com/s1len7/MMM-mmpm) `fix/toggle-loop-const` | 모듈 표시/숨김 후 응답이 오지 않는 버그 수정 | [Bee-Mar/MMM-mmpm#2](https://github.com/Bee-Mar/MMM-mmpm/pull/2) |

한글 폰트: [한글 폰트](#한글-폰트) 모듈(`setup_korean_font`)이 설치함 (전체 Setup에서 Magic Mirror보다 먼저 실행)
<!-- portainer > docker-compose.yml -->
compose 파일: `docker/magic_mirror/docker-compose.yml`


#### theengs-gateway

- Setup: [scripts/setup_theengs_gateway.sh](scripts/setup_theengs_gateway.sh)
  - 다시 실행 시: 컨테이너가 실행 중이면 건너뜀

<!-- portainer -> docker-compose.yml -->
compose 파일: `docker/theengs-gateway/docker-compose.yml`


### Tailscale

- [Tailscale](https://tailscale.com) 클라이언트 설치와 tailnet 로그인 ([GitHub](https://github.com/tailscale/tailscale), 라이선스 BSD-3-Clause)
- Setup: [scripts/setup_tailscale.sh](scripts/setup_tailscale.sh) (공식 apt 저장소 `pkgs.tailscale.com` 등록 후 `tailscale` 설치, `tailscaled` 서비스 실행, 로그인)
  - 다시 실행 시: `tailscale` 패키지가 설치돼 있고 `tailscaled`가 실행 중이고 로그인돼 있으면 건너뜀 (`SKIP_EXIT=3`)
- 로그인: `.env`의 `TS_AUTHKEY`가 있으면 그 키로 자동 로그인, 없으면 터미널에 뜬 URL을 브라우저에서 열어 로그인 ([.env.example](.env.example) 참고)
  - 키도 터미널도 없으면 로그인만 건너뜀 (SKIP). 나중에 `sudo tailscale up`으로 로그인
- 업데이트는 apt로 받음 (`sudo apt update && sudo apt upgrade`)


## 반납 전 정리 (Cleanup)

설치된 프로그램과 Docker 컨테이너는 유지하고, `silent_sdk` 저장소(다른 `silent_sdk*` 복사본 포함)와 개인정보(저장소 안 `.env`, `~/.gh_token`, 브라우저 로그인 정보)를 삭제합니다. 다른 프로젝트의 `.env`는 지우지 않습니다.

브라우저(Chrome, Edge, Chromium, Firefox)는 프로필마다 쿠키·세션·저장된 비밀번호·계정 토큰·사이트 저장소만 지우고 북마크·기록·확장은 남깁니다. 실행 중인 브라우저는 확인(y/N) 후 종료합니다.

> 저장소 데이터를 쓰는 Docker 컨테이너가 있으면 먼저 중지하세요. 이 스크립트는 컨테이너를 중지·삭제하지 않습니다.

```bash
sudo bash ~/silent_sdk/devices/pi4-display/scripts/cleanup.sh
sudo bash ~/silent_sdk/devices/pi4-display/scripts/cleanup.sh --dry-run
sudo bash ~/silent_sdk/devices/pi4-display/scripts/cleanup.sh --force
```

주의: 저장소 루트 전체를 삭제합니다. 설치된 패키지는 제거하지 않습니다.


<!-- 여기까지 진행 -->
<!-- 
## 진행 예정

### duplicati


### openvoiceos

`.config/mycroft/mycroft.conf`


### openclaw
 -->
