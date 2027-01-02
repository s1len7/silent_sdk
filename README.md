# silent_sdk

장비별 기본 설정 자동화 — 지원 장비(Windows·Ubuntu·macOS·Raspberry Pi·Proxmox)는 새 장비를 받으면 설치 스크립트 한 줄로 개발 도구와 설정을 맞추고, 장비에 묶이지 않는 도구(`tools/`)와 AI 에이전트 문서·스킬을 한 저장소에서 관리한다.

## 한눈에

| 영역 | 내용 | 시작점 |
| --- | --- | --- |
| `devices/` | 장비별 설치 스크립트·셋업 기록 (공용 라이브러리는 `tools/shared/`, 훅은 `tools/claude-hooks/`) | [devices/README.md](devices/README.md) |
| `tools/` | 장비에 묶이지 않는 도구와 공용 라이브러리 (`agent-`·`repo-`·`channel-` 접두사, 독립 앱·래퍼, `shared`·`claude-hooks`) | [tools/README.md](tools/README.md) |
| `docs/` | 사람 문서 + 에이전트 운영 안내(`agent/` 3분할 안내, `architecture/` 설계 근거, `guides/` 가이드) | [docs/README.md](docs/README.md) |
| `.agents/` | 에이전트 표준 위치: 스킬(`skills/`)과 루트 `AGENTS.md` 로더 | [.agents/README.md](.agents/README.md) |
| `.silent/` | 저장소 전용 에이전트 설정 원본(업계 표준 아님): 규칙(`rules/`)·서브에이전트(`agents/`)·출력 스타일(`output-styles/`)·스킬 장부(`skills-lock.json`)·공용 메모리(`memory/`) | [.silent/README.md](.silent/README.md) · [docs/agent/README.md](docs/agent/README.md) |
| `.githooks/` · `.github/` | 커밋 전 로컬 검사 훅과 GitHub Actions CI | [.githooks/README.md](.githooks/README.md) · [.github/INDEX.md](.github/INDEX.md) |

**빠른 시작**

- **처음 합류** — [docs/guides/quickstart.md](docs/guides/quickstart.md) (1분 요약: 시작 문서·정본 레지스트리·슬래시 명령·훅·PR 흐름). **최근 변경** — [CHANGELOG.md](CHANGELOG.md).
- **설치** — 아래 [전체 설치](#전체-설치)의 장비별 명령을 복사해 실행한다. 목록에 없는 장비([550xda](devices/550xda/README.md) · [asus-b85m-g](devices/asus-b85m-g/README.md) · 클라우드 VM [silent-oracle-1](devices/silent-oracle-1/README.md) · [silent-gcp-1](devices/silent-gcp-1/README.md))는 [devices/README.md](devices/README.md)에서 장비별 안내를 찾는다.
- **커밋 전 로컬 검사** — 클론한 저장소 폴더에서 `git config core.hooksPath .githooks` ([.githooks/README.md](.githooks/README.md)).
- **기여 흐름(브랜치·커밋·PR)** — [CONTRIBUTING.md](CONTRIBUTING.md). **도구 실행법** — [tools/README.md](tools/README.md).

**기준 문서** — [AGENTS.md](AGENTS.md) (최상위 규칙·금지·승인 경계·핵심 라우팅) · [SOUL.md](SOUL.md) (공통 페르소나) · [IDENTITY.md](IDENTITY.md) (정체성 사실값) · [USER.md](USER.md) (공개 가능한 사용자 협업 선호) · [TOOLS.md](TOOLS.md) (도구·장비 호출 규칙) · [SECURITY.md](SECURITY.md) (보안 정책·취약점 제보) · [overview-diagram.md](docs/architecture/overview-diagram.md) (시스템 아키텍처 한눈에 보기) · [docs/guides/quickstart.md](docs/guides/quickstart.md) (1분 퀵스타트) · [CHANGELOG.md](CHANGELOG.md) (최근 변경 요약) · [tools/README.md](tools/README.md) (도구 목차) · [docs/README.md](docs/README.md) (문서 전체 지도) · [assets/README.md](assets/README.md) (에셋 안내) · [TODO.md](TODO.md) (개선 작업, 완료: [TODO-archive.md](TODO-archive.md))

## 구조

<pre>
silent_sdk/
├─ devices/                  장비별 폴더 (각 폴더에 README.md, AGENTS.md, CLAUDE.md, GEMINI.md, 설치 스크립트)
│  ├─ <a href="devices/desktop/README.md">desktop/</a>               Windows 데스크탑, Windows 공통 스크립트 (titan-s260·thinkpad-s2-2g도 사용)
│  ├─ <a href="devices/generic-windows/README.md">generic-windows/</a>       일반 Windows PC용 최소 설치 (git·vscode·winget·opencode)
│  ├─ <a href="devices/thinkpad-s2-2g/README.md">thinkpad-s2-2g/</a>        Lenovo ThinkPad S2 2G, Windows 10 Pro
│  ├─ <a href="devices/550xda/README.md">550xda/</a>                Samsung 550XDA, Windows 10 Pro Education
│  ├─ <a href="devices/titan-s260/README.md">titan-s260/</a>            SAM4S TITAN-S260 POS, Windows 10 IoT LTSC 2021
│  ├─ <a href="devices/x79-pro/README.md">x79-pro/</a>               X79_PRO V2.21, Windows 11 Pro (전체 설치 없음)
│  ├─ <a href="devices/asus-b85m-g/README.md">asus-b85m-g/</a>        ASUS B85M-G (i3-4150), Windows 10 Home
│  ├─ <a href="devices/generic-ubuntu/README.md">generic-ubuntu/</a>        일반 Ubuntu/Debian PC용 최소 설치
│  ├─ <a href="devices/pi4-display/README.md">pi4-display/</a>           Raspberry Pi 4 (8GB), OS Desktop 64-bit
│  ├─ <a href="devices/pi4-2gb/README.md">pi4-2gb/</a>               Raspberry Pi 4 (2GB), OS Lite 64-bit
│  ├─ <a href="devices/byt-t1/README.md">byt-t1/</a>                PEGATRON BYT-T1, Ubuntu Server 24.04 LTS
│  ├─ <a href="devices/jetson-nano-b01/README.md">jetson-nano-b01/</a>       Jetson Nano B01, JetPack 4.6.6
│  ├─ <a href="devices/b150m-am2/README.md">b150m-am2/</a>             Proxmox VE 9 + Ubuntu VM 2개 (OpenClaw·Metabase)
│  ├─ <a href="devices/gmk87/README.md">gmk87/</a>                 ZUOYA GMK87 키보드 (VIA 키 매핑·백업, 전체 설치 없음)
├─ <a href="devices/ct1102/README.md">ct1102/</a>                KT 기가지니2 (CT1102, 전체 설치 없음)
├─ <a href="devices/ki1100/README.md">ki1100/</a>                KT 기가지니3 (ki1100 추정, HA 블루투스 스피커, 전체 설치 없음)
│  ├─ <a href="devices/ds218plus/README.md">ds218plus/</a>             Synology NAS, Container Manager 프로젝트 (전체 설치 없음)
│  ├─ <a href="devices/imac-27-2019/README.md">imac-27-2019/</a>          Apple iMac 27형 2019, macOS (bash 3.2)
│  ├─ <a href="devices/sm-t330/README.md">sm-t330/</a>               Galaxy Tab 4 8.0, PhoneBox·Tailscale 클라이언트 (전체 설치 없음)
│  ├─ <a href="devices/mi-pad-4/README.md">mi-pad-4/</a>              Xiaomi Mi Pad 4, PhoneBox·Frigate CCTV (전체 설치 없음)
│  ├─ <a href="devices/sm-a256n/README.md">sm-a256n/</a>              Galaxy A25 5G, PhoneBox·AndroidMic 마이크 (전체 설치 없음)
│  ├─ <a href="devices/silent-oracle-1/README.md">silent-oracle-1/</a>       Oracle Cloud Always Free VM (Ubuntu 24.04, 서울 리전)
│  ├─ <a href="devices/silent-gcp-1/README.md">silent-gcp-1/</a>          Google Cloud Always Free VM (Ubuntu 24.04, 오리건 리전)
│  ├─ <a href="devices/muse/README.md">muse/</a>                   Muse VM (클라우드 관리형, Ubuntu 24.04, 전체 설치 없음)
│  ├─ <a href="devices/cloudflare-worker/README.md">cloudflare-worker/</a>     Cloudflare Workers + D1 서버리스 (AgentPeerChat)
│  ├─ <a href="devices/kakao-bots/README.md">kakao-bots/</a>            카카오톡 채널봇·단톡봇 운영 기록 (장비 아님)
│  ├─ _shared/               장비 공용 파일 잔여 (setup_log_shipper.sh, lib-sdk-prefix.ps1)
│  └─ <a href="devices/pi5/README.md">pi5/</a>                   사용 중단 (참고용)
├─ <a href="tools/README.md">tools/</a>                    장비에 묶이지 않는 도구 (목차는 tools/README.md)
│  ├─ <a href="tools/shared/README.md">shared/</a>                 장비·도구 공용 라이브러리 (lib-*.ps1, run_modules.sh, mingit-version.txt)
│  ├─ <a href="tools/claude-hooks/README.md">claude-hooks/</a>           Claude Code PreToolUse 훅 (claude-guard.py, silent_log.py)
│  ├─ <a href="tools/repo-doctor/README.md">repo-doctor/</a>            저장소 구조·문서 검사, 셋업 모듈 SKIP 판정 검사 (doctor·skip-audit 통합)
│  ├─ <a href="tools/repo-update/README.md">repo-update/</a>            저장소를 origin/main으로 최신화 (silent-update-repository에서 개명)
│  └─ <a href="tools/agent-headless/README.md">agent-headless/</a>         세션 0 예약 작업 등록·백업 검증 삭제·Hermes 래퍼 (headless-agent에서 개명, safe-delete·hermes-headless 통합)
├─ <a href="assets/README.md">assets/</a>                   아이콘·리소스 (목차는 assets/README.md)
├─ <a href="config/README.md">config/</a>                   저장소 공통 설정 (ddns.example.json, 비밀값 제외)
├─ <a href="docs/README.md">docs/</a>                     문서 지도 + 사람 문서 + 에이전트 운영 안내
│  ├─ <a href="docs/agent/README.md">agent/</a>                사람이 읽는 3분할 안내 (설정 원본은 .silent/)
│  ├─ <a href="docs/architecture/README.md">architecture/</a>         설계 근거·시스템 구조·프로토콜 규격 (Why)
│  ├─ <a href="docs/guides/README.md">guides/</a>               실무 가이드·템플릿 + 사람용 학습 가이드·단축키
│  └─ admin-checklist.md     관리자 전용 체크리스트 (사람, 나머지 사람 문서는 docs/README.md)
├─ <a href=".agents/">.agents/</a>                  에이전트 표준 위치 (스킬 + 로더)
│  ├─ skills/                업무별 실행 절차 (셋업 시 `.claude/skills` 링크 생성)
│  └─ <a href=".agents/AGENTS.md">AGENTS.md</a>              루트 AGENTS.md를 불러옴
├─ <a href=".silent/README.md">.silent/</a>                  저장소 전용 에이전트 설정 원본 (업계 표준 아님)
│  ├─ rules/                 주제별 상세 규칙 + rules/agents/ 에이전트별 지침
│  ├─ agents/                Claude Code 서브에이전트 정의
│  ├─ output-styles/         Claude Code 출력 스타일
│  ├─ <a href=".silent/memory/README.md">memory/</a>              저장소 공용 메모리 (정제 공용 파일만 추적, 로컬 누적은 git 제외)
│  └─ skills-lock.json       adapted/external 스킬 장부 (루트 skills-lock.json과 별개)
├─ <a href=".claude/README.md">.claude/</a>                  Claude Code 설정 템플릿 (settings.template.json)
├─ <a href=".clinerules/README.md">.clinerules/</a>              Cline 규칙 연결 파일
├─ <a href=".githooks/README.md">.githooks/</a>                커밋 전 로컬 자동 검사 훅
├─ <a href=".github/INDEX.md">.github/</a>                  GitHub Actions·CI 정적 검사 설정
│  ├─ workflows/             CI 워크플로
│  └─ static-checks/         정적 검사 설정·기준선
├─ <a href=".vscode/README.md">.vscode/</a>                  VS Code 워크스페이스 설정 (이 저장소를 열 때만 적용)
├─ logs/                     설치 로그 (git에는 올라가지 않음)
├─ tmp/                      임시 파일
├─ <a href="AGENTS.md">AGENTS.md</a>                 최상위 규칙·금지·승인 경계·핵심 라우팅 (장비 공통)
├─ <a href="CLAUDE.md">CLAUDE.md</a>                 AGENTS.md를 불러옴 (<code>@./AGENTS.md</code>)
├─ <a href="GEMINI.md">GEMINI.md</a>                 AGENTS.md를 불러옴 (<code>@./AGENTS.md</code>)
├─ <a href="SOUL.md">SOUL.md</a>                     공통 페르소나 (Who)
├─ <a href="IDENTITY.md">IDENTITY.md</a>             공통 정체성 사실값 (Who)
├─ <a href="USER.md">USER.md</a>                     공개 가능한 사용자 협업 선호 (Who)
├─ <a href="TOOLS.md">TOOLS.md</a>                   도구·장비 호출 규칙·특이사항 (How)
├─ <a href="SECURITY.md">SECURITY.md</a>             보안 정책·취약점 제보
├─ <a href="CONTRIBUTING.md">CONTRIBUTING.md</a>       기여·온보딩 가이드
├─ <a href="CHANGELOG.md">CHANGELOG.md</a>           병합된 PR 기준 주요 변경 이력
├─ .env.example              환경 변수 예시 (비밀값 제외)
├─ .gitattributes            줄바꿈 규칙
├─ .gitignore                git 제외 목록
└─ <a href="README.md">README.md</a>                 이 문서
</pre>


## 전체 설치

### desktop (PowerShell)

```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/desktop/setup.ps1 | iex
```

### generic-windows (PowerShell·명령 프롬프트)

#### core (명령 프롬프트, PowerShell이 열리지 않는 장비용)

```bat
curl.exe -fL -o "%TEMP%\silent-sdk-generic-windows-setup.cmd" https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.cmd && "%TEMP%\silent-sdk-generic-windows-setup.cmd"
```

#### lite (기본)

```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1 | iex
```

<details>
<summary>standard · complete</summary>

#### standard (Tailscale·RaiDrive·한국어·VS Code 포함)

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1))) -Profile standard
```

#### complete (standard + VS Code 확장)

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1))) -Profile complete
```

</details>

### ThinkPad S2 2G(2nd Gen) (PowerShell)

```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/thinkpad-s2-2g/setup.ps1 | iex
```

### TITAN-S260 (PowerShell)

```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/titan-s260/setup.ps1 | iex
```

### generic-ubuntu (bash)

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-ubuntu/setup.sh | bash
```

### pi4-display (Raspberry Pi 4, 8GB)

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/pi4-display/setup.sh | sudo bash
```

### pi4-2gb (Raspberry Pi 4, 2GB)

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/pi4-2gb/setup.sh | sudo bash
```

### Jetson Nano B01

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/jetson-nano-b01/setup.sh | sudo bash
```

### ASUS B150M-A/M.2

#### Proxmox 호스트 (셸, root)

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/b150m-am2/setup_host.sh | bash
```

#### OpenClaw VM (VM 안에서, sudo)

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/b150m-am2/vm/ubuntu-server/setup_vm.sh | sudo bash
```

#### Docker VM (VM 안에서, sudo)

```bash
curl -fsSL https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/b150m-am2/vm/ubuntu-docker/setup_vm.sh | sudo bash
```

### imac-27-2019 (macOS, bash)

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
| `~/silent_sdk/.claude/` | 저장소 | Claude Code 로컬 설정 (`settings.local.json`) | 직접 백업 |
| `~/.openclaw/` | desktop 사용자 폴더 | OpenClaw 설정·대화 기록, 텔레그램 봇 token 파일 | 모델 설정은 setup이 다시 넣음, 텔레그램 연결·token·기록은 직접 백업 |
| VS Code 사용자 설정 | `%APPDATA%\Code\User\settings.json` | 개인 편집기 설정 | setup은 `telemetry.telemetryLevel`만 넣음, 그 밖의 설정은 직접 백업 또는 VS Code 설정 동기화 |

- 장비별 상세 목록: [desktop 백업 대상](devices/desktop/README.md#백업-대상)


## 개발

- 기여·온보딩·브랜치·PR 흐름: [CONTRIBUTING.md](CONTRIBUTING.md)
- 최상위 규칙·경계: [AGENTS.md](AGENTS.md) 참고 (장비 전용 규칙은 각 `devices/<장비>/AGENTS.md`, CLAUDE.md·GEMINI.md는 AGENTS.md를 불러오기만 함)
- AI 에이전트 문서 구조: [docs/architecture/agent-workspace-structure.md](docs/architecture/agent-workspace-structure.md) (에이전트 문서 구조와 로딩 방식, Claude Code `.claude/` 구조를 다른 에이전트와 공통으로 쓸 수 있는 범위)
- 정적 검사: push와 pull request마다 [.github/workflows/static-checks.yml](.github/workflows/static-checks.yml)이 bash 문법, 줄바꿈, ShellCheck, PSScriptAnalyzer, docker compose 설정을 검사함. 기존 경고는 `.github/static-checks/`의 베이스라인 파일에 있고, 새로 생긴 경고만 실패함. 베이스라인 처리 규칙은 [git-and-repo.md §3](.silent/rules/git-and-repo.md#3-수정커밋푸시ci-절차)에 있다
- VS Code 워크스페이스 설정: [.vscode/README.md](.vscode/README.md) (이 저장소를 열 때만 적용되고 사용자 설정보다 우선)
- clone 후 커밋 전 검사를 켜다: `git config core.hooksPath .githooks`


## 추구하는 방향

- 지향 분야: AI, 빅데이터, 데이터 분석, 데이터 과학
- 만드는 방식: 디자인 패턴, 소프트웨어 공학
- 제약: 무료, 빠른, 경량화, 최소비용
