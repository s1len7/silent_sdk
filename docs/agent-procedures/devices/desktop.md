# desktop 전용 상세 절차 (how)

> 이 문서는 [devices/desktop/AGENTS.md](../../../devices/desktop/AGENTS.md)의 how 원문이다. 본문에는 what만 남기고, 해당 업무를 할 때만 이 문서를 연다. 충돌하면 AGENTS.md를 따른다.

---

> 이 파일의 규칙은 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (공통 규칙도 함께 읽고 따를 것)

## desktop 전용

- 대상: Windows 10 이상, Windows PowerShell 5.1
- 기능 하나당 `scripts/setup-<기능>.ps1` 모듈 하나로 만들고, `devices/desktop/setup.ps1`에 호출 한 줄과 devices/desktop/README.md에 해당 기능 섹션을 추가할 것
- `.ps1` 파일은 ASCII만 사용할 것 (주석도 영어)
  - `irm | iex`와 BOM 없는 파일을 PowerShell 5.1에서 실행할 때 한글이 깨지므로 공통 규칙의 "주석은 한글"보다 우선함
- 스크립트 공통 형식
  - `$ErrorActionPreference = 'Stop'`, TLS 1.2 설정
  - 관리자 권한으로 실행되는 것을 전제로 함 (권한 상승은 `devices/desktop/setup.ps1`이 담당)
  - 설치 파일은 `$env:TEMP`에 받고, 공식 배포 주소나 GitHub releases의 최신 버전을 사용할 것
  - 설치 프로그램의 종료 코드를 확인하고 실패하면 `throw`할 것 (재부팅 필요 코드 3010은 성공으로 봄)
  - 맨 앞에서 이미 설정돼 있는지 확인하고, 그렇다면 다운로드 없이 `$global:SetupStepSkipped = $true` 후 `return` (진입점이 SKIP으로 표시, 다시 실행 시 실패한 단계만 진행)
    - 일부만 돼 있으면 빠진 부분만 처리할 것 (예: 설치는 돼 있고 설정만 빠짐)
    - README 해당 기능에 `다시 실행 시:` 줄로 확인 기준을 적을 것
  - 설치 프로그램 로그는 `$env:SILENT_SDK_LOG_DIR`(없으면 `$env:TEMP`)에 `<기능>-install.log`로 남길 것
- 진입점(`setup.ps1`)은 각 단계를 `devices/generic-windows/scripts/lib-log.ps1`의 `Invoke-Step`으로 실행함 (실패해도 다음 단계 진행, 로그는 저장소 `logs/<플랫폼>-<시각>/`)
- Windows 공통 모듈(git, vscode, winget, nodejs, opencode)은 `devices/generic-windows/scripts/`에 있고 desktop도 그것을 호출함 (수정 시 titan-s260·thinkpad-s2-2g에 미치는 영향도 확인할 것)
- desktop에서 쓰는 모든 AI 에이전트의 전역 지침서에 `~/silent_sdk/AGENTS.md`를 따르라는 내용을 넣을 것 (지침서가 없으면 만들 것)
  - 규칙 본문, 마커 블록 적용 함수, 에이전트별 대상 경로 표는 `scripts/lib-agent-rules.ps1` 한 곳에 두고, 각 에이전트 설치 스크립트가 자기 설치를 마친 뒤(또는 이미 설치돼 건너뜀인 경우에도) 자기 규칙만 적용함. 설치가 실패하면 규칙을 적용하지 않음
  - 현재 대상은 Claude Code·OpenClaw·OpenCode·Kilo·Codex·Gemini CLI·Cline CLI·Antigravity CLI·Hermes Agent·Kiro CLI·Devin CLI·Grok Build CLI이며, 에이전트를 새로 추가할 때도 빠뜨리지 말 것 (Freebuff CLI는 공식 문서에 전역 지침서 경로가 없어 제외했고, 그 근거는 `lib-agent-rules.ps1` 주석에 적음)
  - 저장소 스킬(`.agents/skills/`)을 못 읽는 에이전트에는 `lib-agent-rules.ps1`이 공용 스킬을 그 에이전트의 스킬 폴더로 복사함 (새 에이전트는 `$script:AgentRulesTable`에 지침서와 스킬 폴더를 함께 적을 것)
  - Claude Code는 같은 라이브러리가 개인 스킬 폴더(`~\.claude\skills`)에 저장소 스킬마다 링크(junction)를 만들어 모든 프로젝트에서 쓰게 함 (복사하지 않음)
- Claude Code 전역 설정(`~\.claude\settings.json`)에 넣을 값은 `../_shared/config/claude-settings.json`에 두고 `scripts/setup-claude-settings.ps1`로 반영할 것 (전역 설정 파일을 직접 고치지 않음)
- OpenClaw Gateway는 NAS(ds218plus)에서 실행되고 desktop에는 Companion만 둠. 전체 Setup의 OpenClaw 단계는 원격 연결(`scripts/setup-openclaw-remote.ps1`) 하나뿐이며, 로컬 Gateway 스크립트(`setup-openclaw-gateway.ps1`, `setup-openclaw-companion.ps1`)는 실행하지 않음 (삭제 여부는 미결정)

## 애드온 등록 대상 정본

애드온 모듈이 어느 에이전트에 등록하는지의 정본 표다. 모듈을 고칠 때 이 표와 맞추고, 대상을 바꿀 때는 표를 먼저 고친다. 감지는 설정 폴더가 아니라 실행 파일 존재 기준이다(`scripts/lib-agent-detect.ps1`). 설정 폴더만 있고 실행 파일이 없으면 등록을 건너뛰고 경고를 남긴다.

| 애드온 | 등록 대상 | 비고 |
|---|---|---|
| Superpowers·Anthropic 스킬 | Claude Code, OpenCode, Kilo, Devin CLI, OpenClaw | Devin CLI는 플러그인이 없고 공용 `~/.agents/skills`를 읽어 그 폴더에 설치 (skills CLI의 devin 대상은 Windows에서 안 읽는 `~/.config/devin/skills`에 씀) |
| Ponytail | Claude Code, OpenCode, Kilo, OpenClaw | Devin용 플러그인이 없고 skills CLI 설치 경로는 확인되지 않아 제외 |
| Arena 스킬 | Junie CLI | 전역 `~/.junie/skills/arena`; 원본 실행부는 Claude Code Agent 도구에 의존 |
| Humanizer·korean-humanizer·find-skills | 전역 `~/.agents/skills` | 에이전트별 등록 없음. 공용 스킬 폴더를 읽는 에이전트(Devin CLI 포함)가 사용 |
| Claude Code Setup | Claude Code | Claude Code 전용 플러그인 |
| Chrome DevTools·Context7·Playwright MCP | Claude Code, OpenCode, Codex, Gemini CLI, Kilo, Devin CLI, OpenClaw | Devin CLI는 `%APPDATA%\devin\mcp_config.json`의 `mcpServers`에 직접 추가. Cline·Antigravity·Kiro·Freebuff·Hermes·Junie는 MCP 등록 경로를 공식 문서로 확인하기 전에는 제외 |
| REA | REA CLI가 감지하는 에이전트 전체 | 감지·등록을 REA CLI에 위임 (`rea setup --all-detected`) |
| graphify | Claude Code, Codex, OpenCode, Kilo, Gemini CLI, Antigravity CLI, Cursor, Copilot, 공용 agents | graphify가 지원하는 hermes·kiro 플랫폼은 대상 확대라 별도 결정 후 추가 |
| Obsidian | 앱 설치 + 전역 스킬 (`-a '*'`) | 에이전트별 등록 없음 |
| agent-browser | OpenCode·OpenClaw 스킬, Claude Code 플러그인 | Kilo·Devin CLI는 공용 스킬 폴더(`~/.agents/skills`)를 읽어 별도 등록 없음 |
| OpenCLI | 없음 | 도구 설치만. 스킬 파일이 없으면 경고 |
| Reason Network | Reason CLI 자체 등록 + Kilo, Cline CLI, Devin CLI, OpenClaw | 자체 등록 대상은 Reason CLI가 정함. Devin CLI는 `%APPDATA%\devin\mcp_config.json`에 직접 추가 |
