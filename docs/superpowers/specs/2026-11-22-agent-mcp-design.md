# AI 에이전트 MCP 설치 (Chrome DevTools) 설계

- 날짜: 2026-11-22
- 대상 장비: `devices/imac-27-2019/`, `devices/desktop/`
- 상태: 구현 완료 (검증 결과는 아래)

## 목적

이 저장소로 셋업한 장비에서 쓰는 모든 AI 에이전트가 Chrome DevTools MCP
(`chrome-devtools-mcp`)를 쓸 수 있게 한다. 지금은 `setup_agent_skills`가 스킬·플러그인만
설치하고 MCP 서버는 하나도 등록하지 않는다.

## 범위

포함:

- imac-27-2019: `scripts/setup_agent_mcp.sh` 신규
- desktop: `scripts/setup-agent-mcp.ps1` 신규
- desktop: `scripts/setup-codex-cli.ps1` 신규 (Codex CLI가 없어서 함께 추가)
- desktop: `scripts/setup-agent-rules.ps1`의 `$agents`에 Codex·Gemini CLI·Cline CLI 추가
  (`~\.codex\AGENTS.md`, `~\.gemini\GEMINI.md`, `~\.agents\AGENTS.md`)
- 각 장비 `setup` 진입점의 모듈 목록에 추가 (MCP는 기존 `agent-skills` 바로 다음, Codex CLI는 `gemini-cli` 앞)
- 각 장비 README에 `### AI 에이전트 MCP` 절, desktop README에 `### Codex CLI` 절 추가

제외(비목표):

- Chrome 자동 설치 (imac은 관리자 권한 없음, desktop은 이미 `setup-chrome.ps1`이 담당)
- 기존 `opencli` 브라우저 도구 대체·정리
- Chrome DevTools MCP 외 다른 MCP 서버
- Cline CLI에 MCP 등록 (MCP를 CLI로 추가하는 명령이 없음)

## 대상 에이전트와 방식

공통 명령: `npx -y chrome-devtools-mcp@latest --no-usage-statistics`

| 장비 | 에이전트 | 등록 방법 |
| --- | --- | --- |
| 공통 | Claude Code | 공식 플러그인 `chrome-devtools-mcp@chrome-devtools-plugins` (`plugin marketplace add ChromeDevTools/chrome-devtools-mcp` 후 `plugin install`) |
| 공통 | OpenCode | `opencode mcp add --global chrome-devtools -- npx -y chrome-devtools-mcp@latest --no-usage-statistics` |
| 공통 | Codex | `codex mcp add chrome-devtools -- npx -y … --no-usage-statistics` |
| 공통 | Gemini CLI | `gemini mcp add -s user chrome-devtools npx -y … --no-usage-statistics` |
| 공통 | Kilo | `kilo mcp add`가 대화형 입력만 받으므로 설정 파일(`~/.config/kilo/kilo.jsonc`)의 `mcp` 키에 직접 추가 후 `kilo mcp list`로 확인 |
| desktop만 | OpenClaw | `openclaw mcp add chrome-devtools --command npx --arg -y --arg chrome-devtools-mcp@latest --arg --no-usage-statistics --no-probe` |

- 표의 "공통"은 두 장비 모두, "desktop만"은 desktop에만 해당한다는 뜻이다. 각 장비에서 명령이
  없는 에이전트는 SKIP으로 넘어간다.
- OpenClaw는 텔레그램으로 원격 조작되는 에이전트라 이 PC 크롬(로그인된 사이트 포함)을 제어할 수 있게
  된다. 사용자가 이 범위를 승인했다.
- Cline CLI는 MCP를 CLI로 등록하는 명령이 없어 대상에서 뺀다. 지침서 연결(`~\.agents\AGENTS.md`)은
  Cline CLI 3.x가 전역 규칙 파일로 읽는 경로다 (`@cline/shared`의 `resolveGlobalAgentsRulesPath`).
- Claude Code 플러그인은 MCP 서버 정의에 인자를 넘길 수 없어 사용 통계 옵트아웃이 안 된다.
  플러그인이 버전을 고정(`chrome-devtools-mcp@<버전>`)하므로 업데이트는 `claude plugin update`로 한다.
  이 차이는 README에 적는다.

## desktop Codex CLI 모듈

`devices/desktop/scripts/setup-codex-cli.ps1` (기존 `setup-gemini-cli.ps1`과 같은 형식)

- `npm install -g --allow-scripts=@openai/codex @openai/codex@latest`로 설치, `.cmd` 심을 우선 사용
- `~\.codex` 폴더를 만들어 두어 `setup-agent-rules.ps1`이 지침서를 넣을 수 있게 함
- 설치돼 있으면 SKIP, 로그는 `codex-cli-install.log`
- `setup.ps1`에서는 `kilo-cli` 다음, `gemini-cli` 앞에 둔다 (Node.js가 이미 있는 시점)

## 공통 결정

- **패키지**: `chrome-devtools-mcp@latest`를 `npx`로 실행 (전역 설치 안 함). 공식 문서의 기본 방식이고
  에이전트가 띄우는 프로세스라 별도 업데이트 단계가 없다.
- **사용 통계 옵트아웃**: 기존 `setup_agent_skills`가 `DISABLE_TELEMETRY=1`을 넣는 것과 같은 이유로
  `--no-usage-statistics`를 넘긴다 (Google 기본값은 수집).
- **크롬 실행 방식**: 플래그 없이 실행해 서버가 자기 크롬 인스턴스를 띄우게 한다.
  `--autoConnect`는 크롬을 디버깅 포트로 켜 둬야 해서 자동 셋업에 맞지 않는다.
- **전제 조건**: `npx`(Node.js)와 Chrome이 없으면 그 사실을 실패로 기록하고 안내한다.
  - imac: `/Applications/Google Chrome.app` 확인, 안내만 하고 설치하지 않음
  - desktop: `setup-chrome.ps1`이 먼저 설치하므로 존재 확인만
- **재실행 시 건너뛰기**: 에이전트별로 이미 등록됐는지 확인해 빠진 에이전트만 처리한다.
  - Claude Code: `claude plugin list --json`에 플러그인 ID
  - OpenCode/Codex/Gemini/OpenClaw: 각 `mcp list`(OpenClaw는 `--json`)
  - Kilo: 설정 파일에 `chrome-devtools` 항목
  - 전부 이미 있으면 SKIP (imac exit 3 / desktop `$global:SetupStepSkipped`)
- **로그**: 기존 모듈과 같은 위치·형식 (`agent-mcp-install.log`)
- **스크립트 언어 규칙**: imac은 bash 3.2 호환·한글 주석, desktop은 ASCII 전용·영문 주석

## 검증

- imac: `bash -n`, `shellcheck`, 실제 실행 후 `claude plugin list`, `opencode/codex/gemini mcp list`,
  `kilo mcp list`로 확인
- desktop: PowerShell 파서 검사(`[System.Management.Automation.Language.Parser]`), 실제 실행은
  Windows 장비가 없어 **미확인**으로 보고 (에이전트별 `mcp list`도 사용자가 확인)
- 두 장비 모두 실행 후 `mcp list`에서 `chrome-devtools`가 보이고, 한 번 더 실행했을 때 SKIP이 되는지 확인

### 검증 결과 (2026-11-22)

확인함 (imac-27-2019, 실제 실행):

- 첫 실행에서 Claude Code 플러그인 설치, OpenCode·Codex·Gemini·Kilo 등록 성공
- `claude plugin list --json`, `opencode mcp list`, `codex mcp list`, `gemini mcp list`,
  `kilo mcp list` 모두 `chrome-devtools` 표시
- 두 번째 실행은 5개 모두 "already registered" 후 exit 3 (SKIP)
- `bash -n` 통과, 실행 파일 권한(`+x`) 설정
- 실행 중 고친 버그 두 가지: `set -o pipefail` 때문에 목록 명령이 0이 아닌 코드로 끝나면
  grep이 맞아도 실패로 보이던 문제, Gemini가 목록을 stderr로 내보내는 문제

확인하지 못함:

- `shellcheck` 미설치 → 린트 미확인
- desktop `.ps1`은 이 Mac에 PowerShell이 없어 파서 검사·실행 미확인
- Chrome이 없는 상태의 실패 경로, Kilo 설정에 주석이 섞인 상태의 실패 경로는 실행해 보지 않음

## 대안 검토

- 설정 파일 직접 편집(JSON/TOML): 에이전트마다 형식이 달라 지금 유지되는 CLI 명령을 쓰는 것보다
  위험하다. Kilo만 CLI가 대화형이라 예외로 직접 편집한다.
- Claude Code도 `mcp add`만: 스크립트는 단순하지만 공식 플러그인에 딸린 스킬 7개(디버깅·성능 분석)를
  못 쓴다. 사용자가 플러그인 방식을 선택했다.
- MCP 서버를 전역 npm 설치: `npx`와 결과가 같고 업데이트 관리만 늘어난다.
