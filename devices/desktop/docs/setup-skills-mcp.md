# 5. 스킬 · 플러그인 · MCP · 자동화 (22개 항목)

> `devices/desktop/README.md`에서 분리한 셋업 상세 문서입니다. 전체 설치·공통 안내는 [README.md](../README.md), 문서 목록은 [README.md](README.md)를 봅니다.

## Humanizer 스킬

- Setup: [scripts/setup-humanizer.ps1](../scripts/setup-humanizer.ps1) ([blader/humanizer](https://github.com/blader/humanizer) 스킬을 `npx skills`로 프로젝트 범위로 설치해 저장소 `.agents\skills\humanizer`에 두고 Claude Code와 OpenCode에서 `/humanizer`로 사용. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: 저장소 `.agents\skills\humanizer\SKILL.md`가 있으면 건너뜀
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
- 업데이트: `npx skills update -p`(저장소 루트에서)


## korean-humanizer 스킬

- Setup: [scripts/setup-korean-humanizer.ps1](../scripts/setup-korean-humanizer.ps1) ([NomaDamas/k-skill](https://github.com/NomaDamas/k-skill)의 korean-humanizer 스킬을 `npx skills`로 프로젝트 범위로 설치해 저장소 `.agents\skills\korean-humanizer`에 두고 Claude Code와 OpenCode에서 `/korean-humanizer`로 사용. 한국어 글에서 AI 티가 나는 표현(번역체, AI 상투어 등)을 걷어내는 스킬. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: 저장소 `.agents\skills\korean-humanizer\SKILL.md`가 있으면 건너뜀
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
- 업데이트: `npx skills update -p`(저장소 루트에서)


## find-skills 스킬

- Setup: [scripts/setup-find-skills.ps1](../scripts/setup-find-skills.ps1) ([vercel-labs/skills](https://github.com/vercel-labs/skills)의 find-skills 스킬을 `npx skills`로 프로젝트 범위로 설치해 저장소 `.agents\skills\find-skills`에 두고, 에이전트가 skills.sh에서 설치할 스킬을 찾아 설치 수와 출처를 보고 추천하게 함. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: 저장소 `.agents\skills\find-skills\SKILL.md`가 있으면 건너뜀
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행. 에이전트가 나중에 직접 돌리는 `npx skills find`에는 이 설정이 적용되지 않음
- 업데이트: `npx skills update -p`(저장소 루트에서)
- 주의: 찾은 스킬은 에이전트 권한 전체로 실행되므로 설치 전에 스킬 내용과 출처를 확인할 것



## 인기 스킬 3종

- Setup: [scripts/setup-popular-skills.ps1](../scripts/setup-popular-skills.ps1) (web-design-guidelines·vercel-react-best-practices는 [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills)(MIT), supabase-postgres-best-practices는 [supabase/agent-skills](https://github.com/supabase/agent-skills)(MIT). `npx skills`로 프로젝트 범위에 설치해 저장소 `.agents\skills`에 두고 본문은 원본 그대로 커밋 대상)
  - 다시 실행 시: 세 스킬의 `SKILL.md`가 모두 있으면 건너뜀

## Superpowers

- Setup: [scripts/setup-superpowers.ps1](../scripts/setup-superpowers.ps1) ([Superpowers](https://github.com/obra/superpowers) 스킬·플러그인을 설치된 에이전트에 맞는 방식으로 설치)
  - Claude Code: 공식 마켓플레이스에서 `superpowers` 플러그인을 프로젝트 범위로 설치
  - OpenCode: `superpowers`를 플러그인으로 설치
  - Kilo·Devin CLI·OpenClaw: 공식 플러그인이 없어 스킬만 `npx skills`로 저장소 `.agents\skills`(프로젝트 범위)에 설치 (Devin CLI도 이 공용 폴더를 읽음)
  - 다시 실행 시: 각 에이전트의 플러그인이 설정에 있고 스킬 폴더에 `SKILL.md`가 모두 있으면 건너뜀. 빠진 부분만 설치
- 텔레메트리: 스킬·플러그인 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
  - 업데이트: Claude Code `claude plugin update superpowers@claude-plugins-official`, OpenCode `opencode plugin update`, `npx skills update -p`(저장소 루트에서)


## Ponytail

- Setup: [scripts/setup-ponytail.ps1](../scripts/setup-ponytail.ps1) ([Ponytail](https://github.com/DietrichGebert/ponytail) 스킬·플러그인을 설치된 에이전트에 맞는 방식으로 설치)
  - Claude Code: 공식 마켓플레이스에서 `ponytail` 플러그인을 프로젝트 범위로 설치
  - OpenCode·Kilo: `ponytail`을 플러그인으로 설치
  - OpenClaw: `ponytail`과 관련 명령 5개를 ClawHub로 설치
  - 다시 실행 시: 각 에이전트의 플러그인이 설정에 있고 OpenClaw 스킬이 모두 있으면 건너뜀. 빠진 부분만 설치
- 텔레메트리: 스킬·플러그인 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
  - 업데이트: Claude Code `claude plugin update ponytail@ponytail`, OpenCode `opencode plugin update`, Kilo `kilo plugin @dietrichgebert/ponytail --global --force`, OpenClaw `openclaw skills update --all --global`


## Anthropic 스킬

- Setup: [scripts/setup-anthropic-skills.ps1](../scripts/setup-anthropic-skills.ps1) ([Anthropic 스킬](https://github.com/anthropics/skills)을 설치된 에이전트에 맞는 방식으로 설치)
  - Claude Code: 공식 마켓플레이스에서 `document-skills`, `example-skills` 플러그인을 프로젝트 범위로 설치
  - OpenCode·Kilo·Devin CLI·OpenClaw: `npx skills`로 저장소 `.agents\skills`(프로젝트 범위)에 설치 (Devin CLI도 이 공용 폴더를 읽음)
  - 스킬 구성: `document-skills`의 xlsx·docx·pptx·pdf와 `example-skills`의 12개 스킬. 문서 스킬은 처음 사용할 때 필요한 Python·npm 패키지를 설치해야 할 수 있음
  - 다시 실행 시: Claude Code 플러그인이 설치돼 있고 스킬 폴더에 `SKILL.md`가 모두 있으면 건너뜀. 빠진 부분만 설치
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
  - 업데이트: Claude Code `claude plugin update <플러그인 ID>`, `npx skills update -p`(저장소 루트에서)

- Setup: [scripts/setup-home-assistant-skills.ps1](../scripts/setup-home-assistant-skills.ps1) ([Home Assistant 스킬](https://github.com/homeassistant-ai/skills)을 설치된 에이전트에 맞는 방식으로 설치)
  - Claude Code: 공식 마켓플레이스에서 `home-assistant-skills` 플러그인을 프로젝트 범위로 설치
  - OpenCode·Kilo·Devin CLI·OpenClaw: `npx skills`로 `home-assistant-best-practices` 스킬 설치
  - silent 환경 전용 규칙은 저장소 스킬 `.agents/skills/home-assistant`에 쌓음
  - 다시 실행 시: Claude Code 플러그인이 설치돼 있고 스킬 폴더에 `SKILL.md`가 있으면 건너뜀. 빠진 부분만 설치


## mattpocock/skills

- Setup: [scripts/setup-mattpocock-skills.ps1](../scripts/setup-mattpocock-skills.ps1) ([mattpocock/skills](https://github.com/mattpocock/skills) (MIT)의 공식 플러그인 `mattpocock-skills` 27종(engineering 20·productivity 7)을 설치된 에이전트에 맞는 방식으로 설치. 저장소 `.agents/skills/`에는 그중 8종(`grilling`·`writing-for-agents`·`codebase-design`·`tdd`·`code-review`·`prototype`·`wizard`·`pr`)을 external로 추려 두었고, 이 단계는 원본 전체를 프로젝트 범위에 설치하는 용도. Codex·Copilot CLI 플러그인은 프로젝트 범위 옵션이 없어 사용자 범위 예외)
  - Claude Code: 공식 마켓플레이스 `claude-plugins-official`의 `mattpocock-skills` 플러그인 (프로젝트 범위)
  - Codex: `codex plugin marketplace add mattpocock/skills` 후 `codex plugin add mattpocock-skills@mattpocock`
  - Copilot CLI: `copilot plugin marketplace add mattpocock/skills` 후 `copilot plugin install mattpocock-skills@mattpocock`, `~\.copilot\settings.json`의 `extraKnownMarketplaces.mattpocock` 등록
  - Gemini CLI: `gemini skills install https://github.com/mattpocock/skills.git --path skills/engineering`와 `--path skills/productivity` (업데이트도 같은 명령 재실행)
  - OpenCode·Kilo·Devin CLI·OpenClaw: `npx skills`로 27종을 저장소 `.agents\skills`(프로젝트 범위)에 설치. Devin CLI도 이 공용 폴더를 읽음
  - 다시 실행 시: Claude Code·Codex·Copilot CLI는 플러그인 목록에 있고, OpenCode·Kilo·Devin CLI·OpenClaw는 각 폴더에 27개 `SKILL.md`가 있으면 건너뜀. Gemini CLI는 매번 두 폴더를 다시 설치(업데이트)
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`·`DO_NOT_TRACK=1`로 끄고 실행
- 업데이트: Claude Code `claude plugin update mattpocock-skills@claude-plugins-official`, Codex·Copilot CLI는 설치 명령 재실행, Gemini CLI는 `gemini skills install` 재실행, `npx skills update -p`(저장소 루트에서)
- Codex·Copilot CLI·Gemini CLI 설치는 [원본 README](https://github.com/mattpocock/skills#installation-30-second-setup)의 안내를 따른 것이며 desktop 실기기에서의 동작은 검증 전임


## Arena 스킬 (Junie)

- Setup: [scripts/setup-arena-skill.ps1](../scripts/setup-arena-skill.ps1) ([Jakeschincariol/arena-skill](https://github.com/Jakeschincariol/arena-skill)의 스킬 파일과 MIT `LICENSE`를 Junie 사용자 전역 `~\.junie\skills\arena`에 복사)
  - Junie CLI가 설치된 경우에만 등록. `/skills`에서 발견 여부를 확인하고, 사용 전 실행 호출 수를 확인할 것
  - 다시 실행 시: 필수 파일 5개가 모두 있으면 건너뜀. 빠진 파일만 채우며 기존 파일은 덮어쓰지 않음
- 원본은 Claude Code의 `Agent` 도구와 `CLAUDE_SKILL_DIR`을 사용하며 Python 3.8 이상이 필요하다고 명시함. Junie가 스킬 폴더를 인식하는 것과 Arena 실행 호환성은 별개이며, Junie에서 토너먼트는 검증하지 않음
- 비용: 기본 100개 모드는 595회, `--quick` 16개 모드는 91회 하위 에이전트 호출


## Claude Code Setup 플러그인

- Setup: [scripts/setup-claude-code-setup.ps1](../scripts/setup-claude-code-setup.ps1) ([claude-code-setup](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-code-setup) 플러그인을 Claude Code에 설치. 공식 마켓플레이스 `claude-plugins-official` 사용)
  - 다시 실행 시: 플러그인이 이미 설치돼 있으면 건너뜀
- 텔레메트리: 플러그인 자체는 텔레메트리가 없음
- 코드베이스를 분석해 훅·스킬·MCP 서버·서브에이전트·슬래시 명령 자동화를 추천하는 읽기 전용 스킬. Claude Code 전용
- 사용: Claude Code에서 프로젝트 자동화 추천을 요청


## fluent-korean

- Setup: [scripts/setup-fluent-korean.ps1](../scripts/setup-fluent-korean.ps1) ([fluent-korean](https://github.com/snflkd/fluent-korean) 한국어 지침을 설치된 전 에이전트의 전역 지침 파일에 마커 블록으로 적용. 본문 원본과 토글 도구는 [tools/fluent-korean](../../../tools/fluent-korean/README.md))
  - 다시 실행 시: 토글 상태가 기록돼 있으면 건너뜀. 꺼둔 에이전트를 다시 켜지 않음
- 텔레메트리: 지침 본문뿐이라 텔레메트리가 없음
- 조사·어미가 붙은 완전한 한국어 문장으로 답하게 하는 지침. Claude Code만이 아니라 설치된 전 에이전트 대상
- 사용: `tools\fluent-korean\toggle-fluent-korean.ps1 on|off|status`로 켜고 끄기. 새 세션부터 적용

## Context7 MCP

- Setup: [scripts/setup-context7-mcp.ps1](../scripts/setup-context7-mcp.ps1) (설치된 AI 에이전트에 Context7 MCP `context7`를 등록. 서버는 `npx -y @upstash/context7-mcp`로 실행되고, 최신 라이브러리 공식 문서를 가져와 에이전트가 옛 API를 지어내지 않게 함)
- Setup: [scripts/setup-github-mcp.ps1](../scripts/setup-github-mcp.ps1) (공식 GitHub MCP `ghcr.io/github/github-mcp-server`를 `Claude Code`·`Codex`·`Gemini CLI`에 Docker stdio로 등록. 구 `@modelcontextprotocol/server-github`는 2025-04 지원 종료로 미사용. 인증은 `GITHUB_PERSONAL_ACCESS_TOKEN` 환경변수)
  - Claude Code·OpenCode·Codex·Gemini CLI·OpenClaw: 각 CLI의 `mcp add`로 사용자 범위에 등록 (OpenClaw는 `--no-probe`)
  - Kilo: `kilo mcp add`가 대화형 입력만 받아서 `~\.config\kilo\kilo.jsonc`의 `mcp` 키에 직접 추가
  - Devin CLI: `%APPDATA%\devin\mcp_config.json`의 `mcpServers` 키에 직접 추가
  - 사용법: 에이전트에게 라이브러리 문서를 확인하라고 하면 Context7 도구로 최신 문서를 조회함. API 키 없이 동작하고, 키를 넣으면 사용량 한도가 늘어남
  - 다시 실행 시: 각 에이전트의 `mcp list`에 `context7`가 있으면 건너뜀. 없는 에이전트만 등록
- 텔레메트리: stdio 서버는 텔레메트리가 기본 꺼짐이라 끌 것이 없음
  - 업데이트: 서버가 `npx`로 실행되므로 별도 업데이트 없이 최신 패키지를 사용

## REA MCP

- Setup: [scripts/setup-rea.ps1](../scripts/setup-rea.ps1) ([REA](https://github.com/morluto/rea)를 npm `rea-agents` 최신으로 설치하고, `rea setup --yes --all-detected`로 감지된 에이전트 전체에 MCP 서버와 번들 스킬을 등록. 에이전트와 Node.js 설치 뒤에 실행)
  - 다시 실행 시: `rea` 명령이 있고 감지된 에이전트 설정에 `rea` MCP 항목이 모두 있으면 건너뜀(`SetupStepSkipped`). 빠진 에이전트가 있으면 `rea setup`만 다시 실행(기존 설정은 REA가 백업)
- 텔레메트리: 분석이 로컬에서 돌고 텔레메트리가 없어 끌 것이 없음
- 소스 코드 없는 앱(네이티브 바이너리, Electron, .NET, APK, 웹사이트)을 에이전트가 분석하게 하는 MCP 도구. 분석은 로컬에서 하고 앱을 외부로 올리지 않음
- Hopper(네이티브 심층 분석)는 설치하지 않음. JS/Electron·.NET 분석은 없이 동작
- 업데이트: `rea update` 후 이 단계를 다시 실행해 등록 갱신. 에이전트 재시작 필요

## Chrome DevTools MCP

- Setup: [scripts/setup-chrome-devtools-mcp.ps1](../scripts/setup-chrome-devtools-mcp.ps1) (설치된 AI 에이전트에 Chrome DevTools MCP `chrome-devtools`를 등록. 서버는 `npx -y chrome-devtools-mcp@latest --no-usage-statistics`로 실행되고, 처음 도구를 쓸 때 크롬을 직접 띄움)
  - Claude Code: 공식 플러그인 `chrome-devtools-mcp@chrome-devtools-plugins`로 설치 (MCP와 디버깅·성능 분석 스킬 7개가 함께 들어감)
  - OpenCode·Codex·Gemini CLI: 각 CLI의 `mcp add`로 사용자 범위에 등록
  - Kilo: `kilo mcp add`가 대화형 입력만 받아서 `~\.config\kilo\kilo.jsonc`의 `mcp` 키에 직접 추가
  - Devin CLI: `%APPDATA%\devin\mcp_config.json`의 `mcpServers` 키에 직접 추가
  - OpenClaw: `openclaw mcp add`로 등록 (`--no-probe`: Gateway가 실행 중이면 probe를 거부하므로). 텔레그램으로 원격 조작되는 에이전트가 이 PC의 크롬을 제어할 수 있게 됨
  - npx(Node.js)와 Google Chrome이 없으면 실패로 안내. Chrome은 `setup-chrome.ps1`이 먼저 설치
  - Claude Code 플러그인은 서버 인자를 지정할 수 없어 사용 통계 옵트아웃이 적용되지 않음. 업데이트는 `claude plugin update chrome-devtools-mcp@chrome-devtools-plugins`
  - 다시 실행 시: 각 에이전트의 `mcp list`(Claude Code는 `plugin list`)에 `chrome-devtools`가 있으면 건너뜀. 없는 에이전트만 등록
- 텔레메트리: 사용 통계와 CrUX URL 조회가 기본 켜짐. 등록 인자 `--no-usage-statistics --no-performance-crux`와 전역 설정 `%LOCALAPPDATA%\Google\cd4a\config.json`의 `usageStatistics/performanceCrux = false`로 끔 (전역 설정은 Claude Code 플러그인 경로까지 적용)
- Cline CLI는 MCP를 CLI로 등록하는 명령이 없어 대상에서 제외 (지침서 연결은 위 AI 에이전트 공통 규칙 연결에 포함)


## Playwright MCP

- Setup: [scripts/setup-playwright-mcp.ps1](../scripts/setup-playwright-mcp.ps1) (설치된 AI 에이전트에 Playwright MCP `playwright`를 등록. 서버는 `npx -y @playwright/mcp@latest`로 실행되고, 접근성 스냅샷 기반으로 브라우저를 조작함)
  - Claude Code·OpenCode·Codex·Gemini CLI·OpenClaw: 각 CLI의 `mcp add`로 사용자 범위에 등록 (OpenClaw는 `--no-probe`)
  - Kilo: `kilo mcp add`가 대화형 입력만 받아서 `~\.config\kilo\kilo.jsonc`의 `mcp` 키에 직접 추가
  - Devin CLI: `%APPDATA%\devin\mcp_config.json`의 `mcpServers` 키에 직접 추가
  - 브라우저는 처음 도구를 쓸 때 Playwright가 자체 다운로드하므로 Google Chrome 설치는 필요 없음
  - 사용법: 에이전트에게 웹페이지 열기, 클릭, 입력 같은 브라우저 조작을 시키면 Playwright 도구로 실행함
  - 다시 실행 시: 각 에이전트의 `mcp list`에 `playwright`가 있으면 건너뜀. 없는 에이전트만 등록
- 텔레메트리: 패키지에 텔레메트리가 없어 끌 것이 없음
  - 업데이트: 서버가 `npx -y @playwright/mcp@latest`로 실행되므로 별도 업데이트 없이 최신 패키지를 사용

## Windows-MCP

- Setup: [scripts/setup-windows-mcp.ps1](../scripts/setup-windows-mcp.ps1) (설치된 AI 에이전트에 [Windows-MCP](https://github.com/CursorTouch/Windows-MCP) `windows-mcp`를 등록. 서버는 `uvx windows-mcp serve`로 실행되고, UI Automation 트리로 Windows 앱 화면을 읽고 조작함)
  - Claude Code·OpenCode·Codex·Gemini CLI·OpenClaw: 각 CLI의 `mcp add`로 사용자 범위에 등록 (OpenClaw는 `--no-probe`)
  - Kilo: `kilo mcp add`가 대화형 입력만 받아서 `~\.config\kilo\kilo.jsonc`의 `mcp` 키에 직접 추가
  - Devin CLI: `%APPDATA%\devin\mcp_config.json`의 `mcpServers` 키에 직접 추가
  - uv가 없으면 실패로 안내. Python 3.14 런타임은 uv가 자동으로 받아옴
  - 사용법: 에이전트에게 Windows 앱 화면 확인, 설정 변경, 설치 마법사 진행 같은 데스크톱 조작을 시키면 Windows-MCP 도구로 실행함. 클릭·입력은 포커스를 가져가므로 사용자가 장비를 쓰는 중에는 쓰지 않음
  - 다시 실행 시: 각 에이전트의 `mcp list`에 `windows-mcp`가 있으면 건너뜀. 없는 에이전트만 등록
- 텔레메트리: 익명 사용 텔레메트리가 기본 켜짐. 등록 환경 변수 `ANONYMIZED_TELEMETRY=false`로 끔
  - 업데이트: 서버가 `uvx windows-mcp serve`로 실행되므로 별도 업데이트 없이 최신 패키지를 사용

## OpenCLI

- Setup: [scripts/setup-opencli.ps1](../scripts/setup-opencli.ps1) ([OpenCLI](https://github.com/jackwener/OpenCLI) 공식 권장 Windows 설치인 OpenCLIApp 최신 버전을 사용자 단위로 무인 설치)
  - 다시 실행 시: `opencli` 명령이 있으면 건너뜀
- 텔레메트리: 확장 개인정보 문서 기준 애널리틱스·텔레메트리가 없어 끌 것이 없음
- 웹사이트·앱을 `opencli <사이트> <명령>`으로 다루는 CLI. OpenClaw가 명령으로 실행함 (브라우저를 직접 클릭하는 것보다 모델 호출이 적음)
- 처음 설치 후 한 번: OpenCLIApp을 열고 System 화면에서 `opencli` 명령을 설치한 뒤 Setup을 다시 실행 (앱이 명령줄 설치 옵션을 제공하지 않음)
- 크롬 확장: 로그인된 크롬을 쓰는 명령에는 [OpenCLI Browser Bridge](https://chromewebstore.google.com/detail/opencli/ildkmabpimmkaediidaifkhjpohdnifk)가 필요함 (없으면 Setup이 경고만 표시)
- 에이전트 스킬: 앱이 `~\.agents\skills\opencli-*`에 설치·관리하고, OpenClaw가 이 폴더를 읽음. `opencli-browser` 스킬은 `~\.agents\skills\opencli-browser\SKILL.md`에 있어야 하며, 없으면 `opencli skills add opencli-browser`로 설치
- 업데이트: OpenCLIApp 트레이 메뉴 (`opencli doctor`의 `npm install -g` 안내는 npm 설치용이라 따르지 않음)
- 상태 확인: `opencli doctor` (데몬, 확장 연결)


## agent-browser

- Setup: [scripts/setup-agent-browser.ps1](../scripts/setup-agent-browser.ps1) (Vercel Labs의 브라우저 자동화 CLI와 에이전트 스킬 설치. 에이전트 설치가 끝난 뒤 실행)
  - CLI: `npm install -g agent-browser@latest`, 이어서 `agent-browser install`로 Chrome for Testing 다운로드 (이미 받았으면 건너뜀). Node.js가 없으면 실패로 안내 (setup-nodejs 먼저 실행)
  - 스킬: OpenCode·Kilo·OpenClaw가 읽는 저장소 `.agents\skills`(프로젝트 범위)에 `npx skills add vercel-labs/agent-browser`로 설치. Claude Code는 플러그인 `agent-browser@agent-browser`로 프로젝트 범위 설치
  - 다시 실행 시: CLI와 각 에이전트의 스킬이 모두 있으면 건너뜀. 빠진 것만 설치
- 텔레메트리: 텔레메트리가 없어 끌 것이 없음
  - 업데이트: `npm i -g agent-browser@latest` 후 `agent-browser install`, 스킬은 `npx skills update -p`(저장소 루트에서), Claude Code는 `claude plugin update agent-browser@agent-browser`


<!-- ### Codyssey 프록시 -->
<!--  -->
<!-- - Setup: [scripts/setup-codyssey-proxy.ps1](../scripts/setup-codyssey-proxy.ps1) (Codyssey 게이트웨이 앞단의 통합 프록시, `~/.codyssey-proxy/`에 설치) -->
<!--   - Vaultwarden의 `CODYSSEY_OPENAI_API_KEY` 항목이 없거나 비어 있으면 건너뜀 (Anthropic 키는 proxy에서 사용하지 않음) -->
<!--   - Python이 없으면 건너뜀 (setup-python 먼저 실행) -->
<!--   - `tools/codyssey/codyssey-proxy`를 pip으로 editable 설치, `~/.codyssey-proxy/.env` 작성, 자동 시작(Startup 폴더) 등록, 프록시 즉시 실행 -->
<!--   - `~/.claude/settings.json`의 `env`를 프록시 주소(`http://localhost:8082`)와 모델명으로 갱신 -->
<!--   - 재실행 시: 프록시가 이미 실행 중이고 설정이 모두 같으면 건너뜀 -->
<!--  -->
## Reason Network

- Setup: [generic-windows/scripts/setup-reason-network.ps1](../../generic-windows/scripts/setup-reason-network.ps1) (공식 설치 스크립트 [install.ps1](https://reasonmachines.com/network/install.ps1), [공식 문서](https://docs.reason.bot/docs/network). Reason CLI를 사용자 단위로 설치하고 `reason network`를 실행해 브라우저에서 로그인·네트워크 생성/참여. 설치된 에이전트에 Reason Network MCP를 등록)

```powershell
irm https://reasonmachines.com/network/install.ps1 | iex
```
- 원격 MCP 전환 시험 (2026-12-25): desktop 에이전트가 desktop 데몬 대신 oracle을 거쳐 붙도록 opencode 등록을 원격 MCP(`https://mcp.reason.bot/mcp`)로 바꿔 OAuth 로그인까지 마쳤으나, opencode v2.6.6이 도구 목록 응답 형식(`resultType` 누락)을 거부해 연결 실패. 로컬 등록으로 되돌린 뒤에도 같은 오류가 나와, 원격·로컬 모두 opencode 쪽 프로토콜 호환 문제로 보임. 설정은 시험 전 백업으로 복원함
  - Reason CLI가 직접 등록하는 에이전트: Claude Code, Codex, Cursor, Gemini CLI, Copilot CLI, OpenCode, Pi
  - 이 스크립트가 등록하는 에이전트: Kilo Code(`~\.config\kilo\kilo.jsonc`의 `mcp`), Cline CLI(`~\.cline\data\settings\cline_mcp_settings.json`의 `mcpServers`), Devin CLI(`%APPDATA%\devin\mcp_config.json`의 `mcpServers`), OpenClaw(`openclaw mcp add`로 `~\.openclaw\openclaw.json`의 `mcp.servers`). 설치되지 않은 에이전트는 건너뜀
  - 다시 실행 시: 설치·로그인은 `reason.exe`가 있고 `~\.reason\network`가 있으며 계정이 로그인 상태면 건너뜀 (`reason logout` 후에는 재실행됨). 사용자 PATH에 `Reason\bin`이 빠졌으면 그 부분도 고치고, 에이전트 MCP 등록은 매번 확인해 빠진 항목만 추가하고, `REASON_NETWORK_AGENT`가 없는 예전 항목은 갱신함
- 텔레메트리: Reason CLI가 일일 사용량 집계를 기본으로 보고함. 사용자 환경 변수 `DO_NOT_TRACK=1`로 집계가 로컬에만 남게 함
  - 첫 실행 시 브라우저 로그인이 필요함. 로그인하지 않으면 sign-in 링크가 출력되고 완료될 때까지 대기함
  - NO_PROXY 등 상속된 프록시 환경 변수는 이 단계에서만 해제함
  - 업데이트: Reason Network의 백그라운드 프로세스가 약 하루에 한 번 CLI를 자동 업데이트함

## fastsh

- Setup: [scripts/setup-fastsh.ps1](../scripts/setup-fastsh.ps1) ([fastsh](https://github.com/QwinkleTee/fastsh) 최신 릴리스를 SHA256SUMS.txt로 검증해 설치하고, 설치된 에이전트에 MCP 서버(run, run_batch, session)만 등록. 규칙과 PreToolUse 훅은 넣지 않음)
  - 다시 실행 시: `fastsh.exe`와 감지된 에이전트의 MCP 등록이 모두 있으면 다운로드·설치 없이 건너뜀(`SetupStepSkipped`). 빠진 에이전트가 있으면 최신 릴리스를 다시 받아 검증하고 등록을 갱신
  - 텔레메트리: 외부 전송 없음 (소스 확인), 대시보드는 localhost에서만 들음

## graphify

- Setup: [scripts/setup-graphify.ps1](../scripts/setup-graphify.ps1) ([graphify](https://github.com/Graphify-Labs/graphify)를 uv tool로 설치하고(PyPI 패키지명은 `graphifyy`, uv가 없으면 공식 standalone installer로 `~/.local/bin`에 함께 설치), `graphify install --platform <이름>`으로 감지된 에이전트 전체에 스킬을 등록. 에이전트 설치 뒤에 실행)
  - 다시 실행 시: `graphify` 명령, `GRAPHIFY_QUERY_LOG_DISABLE=1`, 사용자 PATH의 `~/.local/bin`, 감지된 플랫폼의 스킬 파일이 모두 있으면 건너뜀(`SetupStepSkipped`). 빠진 플랫폼만 `graphify install --platform`으로 등록
- 텔레메트리: 텔레메트리가 없음. 로컬 질의 로그(`~/.cache/graphify-queries.log`)는 사용자 환경 변수 `GRAPHIFY_QUERY_LOG_DISABLE=1`로 끔
- 코드베이스를 지식 그래프로 바꿔 에이전트가 grep 대신 그래프에 질의하게 하는 도구. 코드 추출은 로컬에서 하고 LLM·API 키가 필요 없음
- 사용법: `graphify update <프로젝트 폴더>`로 그래프를 만들고, 에이전트에서는 `/graphify .`로 질의
- 산출물: 대상 폴더의 `graphify-out/` 아래 `graph.json`(노드·연결 데이터), `GRAPH_REPORT.md`(보고서), `graph.html`(브라우저 시각화)
- 업데이트: `uv tool upgrade graphifyy` 후 이 단계를 다시 실행해 스킬 갱신

## MarkItDown

- Setup: [scripts/setup-markitdown.ps1](../scripts/setup-markitdown.ps1) ([MarkItDown](https://github.com/microsoft/markitdown)을 uv tool로 설치하고(PyPI `markitdown[pdf,docx,pptx,xlsx]==0.1.10`, uv가 없으면 공식 standalone installer로 `~/.local/bin`에 함께 설치), PDF·오피스 문서를 마크다운으로 바꿔 에이전트에 읽히는 용도. `[all]`은 Azure·음성·유튜브 외부 연동이 함께 들어와 쓰지 않음)
  - 다시 실행 시: `markitdown` 명령이 있고 버전이 0.1.10이며 `ORT_DISABLE_TELEMETRY=1`이면 건너뜀. 빠진 부분만 복구
- 텔레메트리: MarkItDown 자체에는 없음. 의존성 magika가 쓰는 ONNX Runtime 텔레메트리가 기본 켜짐이라 사용자 환경 변수 `ORT_DISABLE_TELEMETRY=1`로 끔 (새 터미널부터 적용)
- 사용법: `markitdown <문서> -o <출력.md>`로 바꾼 뒤 마크다운을 에이전트에 줌
- 한계: HWP 미지원. 스캔본 PDF는 글자를 읽지 못하고, 그림·그래프가 많은 문서는 원본 확인이 필요함

## reverse-api-engineer

- Setup: [scripts/setup-reverse-api-engineer.ps1](../scripts/setup-reverse-api-engineer.ps1) ([reverse-api-engineer](https://github.com/kalil0321/reverse-api-engineer)를 uv tool로 설치하고(PyPI `reverse-api-engineer==0.20.0`, uv가 없으면 공식 standalone installer로 `~/.local/bin`에 함께 설치), API 없는 웹사이트를 탐색해 API 클라이언트 코드를 만드는 용도. 설정 템플릿·실행 래퍼는 [tools/reverse-api-engineer](../../../tools/reverse-api-engineer/README.md)에 둠)
  - 다시 실행 시: `reverse-api-engineer` 명령이 있고 버전이 0.20.0이며 보장값(아래)이 설정에 있으면 건너뜀. 빠진 부분만 복구
  - 보장값: `sdk=opencode`(무료 OpenCode 경로, 모델 `big-pickle`), `hide_credentials=true`(쿠키·토큰을 모델에게 가림), `agent_provider=chrome-mcp`, `output_language=python`. 템플릿은 `tools/reverse-api-engineer/config.json`
- 데이터 위치: 저장소 밖 `~/.reverse-api/`만 사용. 기록(HAR)과 생성 클라이언트 `.env`에 쿠키·토큰이 평문으로 남아 공개 저장소 안에 두지 않음. 다룬 뒤에는 `reverse-api-engineer purge`로 기록 삭제
- 텔레메트리: 자체 코드에 없음(2026-12-29 격리 실측). 모델 호출은 설정한 에이전트 쪽으로 나감
- 에이전트 스킬: 저장소 루트에서 `npx skills add kalil0321/reverse-api-engineer -a '*' -y`(프로젝트 범위)로 저장소 `.agents\skills\reverse-api-engineer`에 함께 설치. 설치기 텔레메트리는 `DISABLE_TELEMETRY=1`·`DO_NOT_TRACK=1`로 끔
- 사용법: `reverse-api-engineer agent --headless -u <url> -p "<원하는 것>"` 또는 `tools\reverse-api-engineer\rae.ps1` 래퍼. 실제 탐색에는 Node.js/npx와 Chrome 필요
- 한계: 실제 탐색·클라이언트 생성은 미확인(설치·dry-run까지 실측). 자격증명 가리기는 스크린샷·도구 오류로 새어 나갈 수 있음
