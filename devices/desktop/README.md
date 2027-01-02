# desktop

- 기본 데스크탑 설정 자동화
- 지원OS: Windows 11


> **목차 안내**: 아래 세부 항목은 원문 손실 없이 **6개 카테고리 문서**로 나누었습니다. 필요한 항목만 열어 보세요. (문서 목차: [docs/README.md](docs/README.md))

| 카테고리 | 문서 | 포함 예시 |
| --- | --- | --- |
| 1. Windows 기본 설정 · 유틸리티 | [docs/setup-windows.md](docs/setup-windows.md) | hostname, 시간, RDP, Chrome, DuckDuckGo, PowerToys, 자동 로그인 |
| 2. 개발 도구 · 런타임 · 보안 | [docs/setup-devtools.md](docs/setup-devtools.md) | Git, Python, VS Code, Cursor, Docker, Node.js, Bitwarden |
| 3. 네트워크 · VPN · 원격 제어 | [docs/setup-network.md](docs/setup-network.md) | Tailscale, TailRemote, Sunshine, Proton VPN |
| 4. AI 에이전트 · CLI · 공통 규칙 | [docs/setup-agents.md](docs/setup-agents.md) | OpenCode, Kilo, Gemini, Cline, Hermes (CLI·Desktop), Junie, Claude Code, Codex |
| 5. 스킬 · 플러그인 · MCP · 자동화 | [docs/setup-skills-mcp.md](docs/setup-skills-mcp.md) | Humanizer, Superpowers, mattpocock/skills, Context7/Playwright MCP, OpenCLI |
| 6. 서비스 · 대시보드 · 봇 · API · 알림 | [docs/setup-services.md](docs/setup-services.md) | Obsidian, Discord, Aside, PhoneBox, Slack Hermes, Vaaya, Happy, Codyssey, 텔레그램 |

## 기능

- 전체 Setup: PowerShell에서 이 한 줄만 실행 ([setup.ps1](setup.ps1)):

```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/desktop/setup.ps1 | iex
```

- 저장소: 실행할 때마다 `~\silent_sdk`에 최신 버전을 받음 (Git이 없으면 먼저 설치, git clone이면 `git pull`, 아니면 새로 clone해서 폴더를 교체하고 `logs`와 `.env`는 유지)
- 실패한 단계가 있어도 나머지 단계는 계속 진행하고, 끝에 단계별 결과(OK/SKIP/FAIL) 요약을 보여줌
- 다시 실행: 같은 명령을 다시 실행하면 이미 설정된 단계는 SKIP하고, 실패했거나 안 된 단계만 다시 진행함 (단계별 확인 기준은 아래 각 기능의 "다시 실행 시" 참고)
- 브라우저 셋업: [Chrome](scripts/setup-chrome.ps1), [Firefox](scripts/setup-firefox.ps1), [DuckDuckGo](scripts/setup-duckduckgo.ps1) — 설정과 다시 실행 기준은 [docs/setup-windows.md](docs/setup-windows.md)
- 로그: `~\silent_sdk\logs\desktop-<시각>\` (`setup.log` 전체 실행 기록, `*-install.log` 설치 프로그램 로그). 실패한 단계가 있으면 자동으로, 없으면 전송할지 물어보고 동의하면 로그 묶음(setup.log와 설치 로그, 비밀값 가리기 후 암호화)을 NAS 수신 전용 HTTPS 엔드포인트로 자동 전송해 디버깅에 씀 (공통 모듈 `devices/generic-windows/scripts/setup-log-shipper.ps1`). 전송이 안 되면 사용자 폴더 대기열(최대 10건, 7일)에 남고 다음 실행 때 재전송하며, 로그인 시 재전송 예약 작업은 기본으로 만들지 않음. 화면에 표시되는 접수 코드를 알려 주면 해당 로그를 골라 읽을 수 있음

## 애드온 등록 대상 정본

애드온 모듈이 어느 에이전트에 등록하는지의 정본 표다. 감지는 설정 폴더가 아니라 실행 파일 존재 기준이다(`scripts/lib-agent-detect.ps1`). 설정 폴더만 있고 실행 파일이 없으면 등록을 건너뛰고 경고를 남긴다.

| 애드온 | 등록 대상 | 비고 |
| --- | --- | --- |
| Superpowers·Anthropic 스킬 | Claude Code, OpenCode, Kilo, Devin CLI, OpenClaw | Devin CLI는 플러그인이 없고 저장소 `.agents/skills`(프로젝트 범위, 본문 커밋 대상)에 설치 |
| [mattpocock/skills](scripts/setup-mattpocock-skills.ps1) | Claude Code, Codex, Copilot CLI, Gemini CLI, OpenCode, Kilo, Devin CLI, OpenClaw | Claude Code·Codex·Copilot CLI는 공식 플러그인, Gemini CLI는 `gemini skills install`로 engineering·productivity 두 폴더, 나머지는 skills CLI로 공개 27종을 저장소 `.agents/skills`(프로젝트 범위)에 설치. Codex·Copilot CLI 플러그인은 프로젝트 범위 옵션이 없어 사용자 범위 예외 |
| [popular skills](scripts/setup-popular-skills.ps1) | skills CLI | web-design-guidelines, vercel-react-best-practices, supabase-postgres-best-practices를 `.agents/skills`(프로젝트 범위)에 설치 |
| Ponytail | Claude Code, OpenCode, Kilo, OpenClaw | Devin용 플러그인이 없고 skills CLI 설치 경로는 확인되지 않아 제외 |
| Arena 스킬 | Junie CLI | 전역 `~/.junie/skills/arena`; 원본 실행부는 Claude Code Agent 도구에 의존 |
| Humanizer·korean-humanizer·find-skills·인기 스킬 3종(web-design-guidelines·vercel-react-best-practices·supabase-postgres-best-practices) | 저장소 `.agents/skills` (프로젝트 범위) | 에이전트별 등록 없음. 공용 스킬 폴더를 읽는 에이전트(Devin CLI 포함)가 사용. 외부 스킬 본문은 원본 그대로 커밋 대상 |
| Claude Code Setup | Claude Code | Claude Code 전용 플러그인 |
| Chrome DevTools·Context7·Playwright MCP | Claude Code, OpenCode, Codex, Gemini CLI, Kilo, Devin CLI, OpenClaw | Devin CLI는 `%APPDATA%\devin\mcp_config.json`의 `mcpServers`에 직접 추가. Cline·Antigravity·Kiro·Freebuff·Hermes·Junie는 MCP 등록 경로를 공식 문서로 확인하기 전에는 제외 |
| REA | REA CLI가 감지하는 에이전트 전체 | 감지·등록을 REA CLI에 위임 (`rea setup --all-detected`) |
| graphify | Claude Code, Codex, OpenCode, Kilo, Gemini CLI, Antigravity CLI, Cursor, Copilot, 공용 agents | graphify가 지원하는 hermes·kiro 플랫폼은 대상 확대라 별도 결정 후 추가 |
| Obsidian | 앱 설치 + 프로젝트 범위 스킬 (`-a '*'`) | 에이전트별 등록 없음 |
| agent-browser | OpenCode·OpenClaw 스킬, Claude Code 플러그인 | Kilo·Devin CLI는 저장소 `.agents/skills`를 읽어 별도 등록 없음 |
| OpenCLI | 없음 | 도구 설치만. 스킬은 앱이 전역 설치(프로젝트 범위 경로 없음, 예외). 스킬 파일이 없으면 경고 |
| Reason Network | Reason CLI 자체 등록 + Kilo, Cline CLI, Devin CLI, OpenClaw | 자체 등록 대상은 Reason CLI가 정함. Devin CLI는 `%APPDATA%\devin\mcp_config.json`의 `mcpServers`에 직접 추가 |

## 백업 대상

- `~\.ssh\` (`C:\Users\<사용자>\.ssh\`): 장비 접속용 ssh 키(`id_rsa`, `id_rsa.pub`, `id_rsa.putty.pub`, `id_rsa.ppk`), 장비별 접속 설정(`config`), 장비 서버 키 목록(`known_hosts`)
  - 개인 키가 들어 있으므로 암호화된 위치에만 백업하고, 이 저장소에는 올리지 말 것
- `devices\desktop\.env` (전체 Setup 기준 `C:\silent_sdk\devices\desktop\.env`): Vaultwarden 서버 주소 `VAULTWARDEN_URL` ([.env.example](.env.example) 참고). API 키와 원격 OpenClaw Gateway 설정은 Vaultwarden 항목으로 관리
  - git에 올라가지 않으므로 직접 백업하고, 위와 같이 암호화된 위치에만 둘 것
- `%USERPROFILE%\.openjarvis\cloud-keys.env`: OpenUltron 두뇌 연결 설정과 API 키. 셋업 모듈이 provider·주소·모델은 다시 보장하지만 API 키는 OmniRoute 발급 키가 없으면 직접 채워야 함
  - git에 올라가지 않으므로 직접 백업하고, 암호화된 위치에만 둘 것

- `setup-headless-duckapi.ps1`: 셋업 스크립트
