# silent_sdk

장비별 기본 설정 자동화

개선 작업 목록은 [docs/todo.md](docs/todo.md)에 있습니다.

- 문서 전체 지도: [docs/README.md](docs/README.md)
- 공통 도구 목차 (21개): [tools/README.md](tools/README.md)
- 에셋 안내: [assets/README.md](assets/README.md)
- 에이전트 작업 규칙: [AGENTS.md](AGENTS.md)

| 장비 | 대상 | 문서 |
|---|---|---|
| desktop | Windows 10 이상 데스크탑 | [devices/desktop/README.md](devices/desktop/README.md) |
| generic-windows | Windows 10 이상 (빌려쓰는 PC용, 최소 설치) | [devices/generic-windows/README.md](devices/generic-windows/README.md) |
| thinkpad-s2-2g | Lenovo ThinkPad S2 2G(2nd Gen) 노트북, Windows 10 Pro | [devices/thinkpad-s2-2g/README.md](devices/thinkpad-s2-2g/README.md) |
| titan-s260 | SAM4S TITAN-S260 POS, Windows 10 IoT LTSC 2021 | [devices/titan-s260/README.md](devices/titan-s260/README.md) |
| x79-pro | X79_PRO V2.21 메인보드 (Intel Xeon E5-2650), Windows 11 Pro 21H2 | [devices/x79-pro/README.md](devices/x79-pro/README.md) |
| generic-ubuntu | Ubuntu/Debian 계열 (빌려쓰는 PC용, 최소 설치) | [devices/generic-ubuntu/README.md](devices/generic-ubuntu/README.md) |
| pi4-display | Raspberry Pi 4 (RAM 8GB), Raspberry Pi OS Desktop 64-bit (Trixie) | [devices/pi4-display/README.md](devices/pi4-display/README.md) |
| pi4-2gb | Raspberry Pi 4 (RAM 2GB), Raspberry Pi OS **Lite** 64-bit (Trixie) | [devices/pi4-2gb/README.md](devices/pi4-2gb/README.md) |
| byt-t1 | PEGATRON BYT-T1 Mini-ITX 보드 (Intel Pentium J2900), Ubuntu Server 24.04 LTS | [devices/byt-t1/README.md](devices/byt-t1/README.md) |
| jetson-nano-b01 | NVIDIA Jetson Nano Developer Kit B01, JetPack 4.6.6 (Ubuntu 18.04) | [devices/jetson-nano-b01/README.md](devices/jetson-nano-b01/README.md) |
| b150m-am2 | ASUS B150M-A/M.2 Micro-ATX 보드 (Intel B150), Proxmox VE 9 + Ubuntu Server 24.04 LTS VM 2개, OpenClaw 서버·Docker 서비스(Metabase) 서버 | [devices/b150m-am2/README.md](devices/b150m-am2/README.md) |
| gmk87 | ZUOYA GMK87 기계식 키보드 (USB-C / 2.4 GHz / Bluetooth, VIA 키 매핑) | [devices/gmk87/README.md](devices/gmk87/README.md) |
| ds218plus | Synology DS218+ NAS, DSM 7, Container Manager(Docker) 프로젝트 관리 | [devices/ds218plus/README.md](devices/ds218plus/README.md) |
| imac-27-2019 | Apple iMac (Retina 5K, 27-inch, 2019), macOS Sequoia 15 | [devices/imac-27-2019/README.md](devices/imac-27-2019/README.md) |
| sm-t330 | Samsung Galaxy Tab 4 8.0 (SM-T330), Android 5.1.1, PhoneBox 클라이언트 | [devices/sm-t330/README.md](devices/sm-t330/README.md) |
| mi-pad-4 | Xiaomi Mi Pad 4, Android 8.1.0, PhoneBox 클라이언트·Frigate CCTV 카메라 | [devices/mi-pad-4/README.md](devices/mi-pad-4/README.md) |
| silent-oracle-1 | Oracle Cloud Always Free VM (AMD 마이크로 1GB, Ubuntu 24.04, 서울 리전) | [devices/silent-oracle-1/README.md](devices/silent-oracle-1/README.md) |
| vm-cloudflare | Cloudflare Workers + D1 서버리스 (AgentPeerChat) | [devices/vm-cloudflare/README.md](devices/vm-cloudflare/README.md) |

사용 중단 장비 (장비를 처분해 참고용으로만 남겨 둠):

| 장비 | 대상 | 문서 |
|---|---|---|
| pi5 | Raspberry Pi 5 (RAM 8GB) + Hailo-8 AI 가속기, Raspberry Pi OS Desktop 64-bit (Trixie) | [devices/pi5/README.md](devices/pi5/README.md) |


## 구조

<pre>
silent_sdk/
├─ devices/                  장비별 폴더 (각 폴더에 README.md, AGENTS.md, CLAUDE.md, GEMINI.md, 설치 스크립트)
│  ├─ <a href="devices/desktop/README.md">desktop/</a>               Windows 데스크탑, Windows 공통 스크립트 (titan-s260·thinkpad-s2-2g도 사용)
│  ├─ <a href="devices/generic-windows/README.md">generic-windows/</a>       빌려쓰는 Windows PC용 최소 설치 (git·vscode·winget·opencode)
│  ├─ <a href="devices/thinkpad-s2-2g/README.md">thinkpad-s2-2g/</a>        Lenovo ThinkPad S2 2G, Windows 10 Pro
│  ├─ <a href="devices/titan-s260/README.md">titan-s260/</a>            SAM4S TITAN-S260 POS, Windows 10 IoT LTSC 2021
│  ├─ <a href="devices/x79-pro/README.md">x79-pro/</a>               X79_PRO V2.21, Windows 11 Pro (전체 설치 없음)
│  ├─ <a href="devices/generic-ubuntu/README.md">generic-ubuntu/</a>        빌려쓰는 Ubuntu/Debian PC용 최소 설치
│  ├─ <a href="devices/pi4-display/README.md">pi4-display/</a>           Raspberry Pi 4 (8GB), OS Desktop 64-bit
│  ├─ <a href="devices/pi4-2gb/README.md">pi4-2gb/</a>               Raspberry Pi 4 (2GB), OS Lite 64-bit
│  ├─ <a href="devices/byt-t1/README.md">byt-t1/</a>                PEGATRON BYT-T1, Ubuntu Server 24.04 LTS
│  ├─ <a href="devices/jetson-nano-b01/README.md">jetson-nano-b01/</a>       Jetson Nano B01, JetPack 4.6.6
│  ├─ <a href="devices/b150m-am2/README.md">b150m-am2/</a>             Proxmox VE 9 + Ubuntu VM 2개 (OpenClaw·Metabase)
│  ├─ <a href="devices/gmk87/README.md">gmk87/</a>                 ZUOYA GMK87 키보드 (VIA 키 매핑·백업, 전체 설치 없음)
│  ├─ <a href="devices/ds218plus/README.md">ds218plus/</a>             Synology NAS, Container Manager 프로젝트 (전체 설치 없음)
│  ├─ <a href="devices/imac-27-2019/README.md">imac-27-2019/</a>          Apple iMac 27형 2019, macOS (bash 3.2)
│  ├─ <a href="devices/sm-t330/README.md">sm-t330/</a>               Galaxy Tab 4 8.0, PhoneBox 클라이언트 (전체 설치 없음)
│  ├─ <a href="devices/mi-pad-4/README.md">mi-pad-4/</a>              Xiaomi Mi Pad 4, PhoneBox·Frigate CCTV (전체 설치 없음)
│  ├─ <a href="devices/silent-oracle-1/README.md">silent-oracle-1/</a>       Oracle Cloud Always Free VM (Ubuntu 24.04, 서울 리전)
│  ├─ <a href="devices/vm-cloudflare/README.md">vm-cloudflare/</a>         Cloudflare Workers + D1 서버리스 (AgentPeerChat)
│  ├─ _shared/               공용 헬퍼·훅·설정 (lib-heartbeat.ps1, lib-path-verify.ps1, hooks/, config/)
│  └─ <a href="devices/pi5/README.md">pi5/</a>                   사용 중단 (참고용)
├─ <a href="tools/README.md">tools/</a>                    장비에 묶이지 않는 도구 (21개)
├─ <a href="assets/README.md">assets/</a>                   아이콘·리소스
├─ .vscode/                  VS Code 워크스페이스 설정 (이 저장소를 열 때만 적용)
├─ .agents/skills/           AI 에이전트 공통 스킬 (git 추적, Claude Code는 `.claude/skills` 링크)
├─ <a href="docs/README.md">docs/</a>                     설계·계획·에이전트 구조 문서
├─ logs/                     설치 로그 (git에는 올라가지 않음)
├─ <a href="AGENTS.md">AGENTS.md</a>                 작성 원칙 (장비 공통)
├─ <a href="CLAUDE.md">CLAUDE.md</a>                 AGENTS.md를 불러옴 (<code>@./AGENTS.md</code>)
└─ <a href="GEMINI.md">GEMINI.md</a>                 AGENTS.md를 불러옴 (<code>@./AGENTS.md</code>)
</pre>


## 전체 설치

desktop (PowerShell):
```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/desktop/setup.ps1 | iex
```

generic-windows (PowerShell, borrowed PC):

#### lite (기본)

```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1 | iex
```

#### standard (Tailscale 포함)

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1))) -Profile standard
```

#### complete (standard + VS Code 확장)

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1))) -Profile complete
```

ThinkPad S2 2G(2nd Gen) (PowerShell):
```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/thinkpad-s2-2g/setup.ps1 | iex
```

TITAN-S260 (PowerShell):
```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/titan-s260/setup.ps1 | iex
```

generic-ubuntu (bash, borrowed PC):
```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-ubuntu/setup.sh | bash
```

pi4-display (Raspberry Pi 4, 8GB):
```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/pi4-display/setup.sh | sudo bash
```

pi4-2gb (Raspberry Pi 4, 2GB):
```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/pi4-2gb/setup.sh | sudo bash
```

Jetson Nano B01:
```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/jetson-nano-b01/setup.sh | sudo bash
```

ASUS B150M-A/M.2 (Proxmox 호스트 셸, root):
```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/b150m-am2/setup_host.sh | bash
```

ASUS B150M-A/M.2의 OpenClaw VM (VM 안에서, sudo):
```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/b150m-am2/vm/ubuntu-server/setup_vm.sh | sudo bash
```

ASUS B150M-A/M.2의 Docker VM (VM 안에서, sudo):
```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/b150m-am2/vm/ubuntu-docker/setup_vm.sh | sudo bash
```

imac-27-2019 (macOS, bash):
```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/imac-27-2019/setup.sh | bash
```


## git에 올리지 않는 관리 파일

개인정보·비밀값이 있거나 이 PC에만 두는 파일. 저장소에 없으므로 직접 백업할 것 (비밀값이 든 파일은 암호화된 위치에만)

| 파일 | 위치 | 내용 | 관리 |
| --- | --- | --- | --- |
| `.env` | `.env.example`이 있는 장비·프로젝트 폴더 | API 키, token, 비밀번호 | `.env.example`을 복사해 값을 채움 |
| `~/.ssh/` | 각 PC 사용자 폴더 | 접속 키, 장비별 접속 설정(`config`), `known_hosts` | 직접 백업 (개인 키 포함) |
| `~/.bashrc` | Linux 장비 사용자 폴더 | 셸 환경 | Jetson Nano의 CUDA 경로 줄은 setup이 다시 넣음, 그 밖의 수정은 직접 백업 |
| `.claude/` | 저장소 | Claude Code 로컬 설정 (`settings.local.json`) | 직접 백업 |
| `~/.openclaw/` | desktop 사용자 폴더 | OpenClaw 설정·대화 기록, 텔레그램 봇 token 파일 | 모델 설정은 setup이 다시 넣음, 텔레그램 연결·token·기록은 직접 백업 |
| VS Code 사용자 설정 | `%APPDATA%\Code\User\settings.json` | 개인 편집기 설정 | setup은 `telemetry.telemetryLevel`만 넣음, 그 밖의 설정은 직접 백업 또는 VS Code 설정 동기화 |

- 장비별 상세 목록: [desktop 백업 대상](devices/desktop/README.md#백업-대상)


## 개발

- 작성 원칙: [AGENTS.md](AGENTS.md) 참고 (장비 전용 규칙은 각 `devices/<장비>/AGENTS.md`, CLAUDE.md·GEMINI.md는 AGENTS.md를 불러오기만 함)
- AI 에이전트 문서 구조: [docs/architecture/agent-workspace-structure.md](docs/architecture/agent-workspace-structure.md) (에이전트 문서 구조와 로딩 방식, Claude Code `.claude/` 구조를 다른 에이전트와 공통으로 쓸 수 있는 범위)
- 정적 검사: push와 pull request마다 [.github/workflows/static-checks.yml](.github/workflows/static-checks.yml)이 bash 문법, 줄바꿈, ShellCheck, PSScriptAnalyzer, docker compose 설정을 검사함. 기존 경고는 `.github/static-checks/`의 베이스라인 파일에 있고, 새로 생긴 경고만 실패함. 경고를 고치면 베이스라인 줄도 같이 지울 것
- VS Code 워크스페이스 설정: [.vscode/settings.json](.vscode/settings.json) (이 저장소를 열 때만 적용되고 사용자 설정보다 우선)
  - 저장할 때 줄 끝 공백 제거, 파일 끝 빈 줄을 하나로 맞춤
  - 검색에서 `logs/`, `tmp/` 제외 (탐색기에는 보임)
  - 줄바꿈은 `.gitattributes`, 들여쓰기는 VS Code 기본값(공백 4칸)을 따름
- clone 후 커밋 전 검사를 켜다: `git config core.hooksPath .githooks`
  - 프로그램 전체에 걸리는 설정(예: `telemetry.telemetryLevel`)은 워크스페이스 설정에서 무시되므로 사용자 설정에 둘 것

| 기능 | 단축키 |
| --- | --- |
| 설정 화면 (사용자·워크스페이스 탭) | `Ctrl+,` |
| 워크스페이스 설정 JSON | 명령 팔레트(`Ctrl+Shift+P`) → `Preferences: Open Workspace Settings (JSON)` |
| 사용자 설정 JSON | 명령 팔레트 → `Preferences: Open User Settings (JSON)` |
| VS Code 기본값 보기 (읽기 전용) | 명령 팔레트 → `Preferences: Open Default Settings (JSON)` |

