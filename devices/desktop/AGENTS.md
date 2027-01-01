> 이 파일의 규칙은 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (공통 규칙도 함께 읽고 따를 것)

## desktop 전용

- 대상: Windows 10 이상, Windows PowerShell 5.1. 공통 스크립트 작성 기준(`$ErrorActionPreference`, `TLS 1.2`, `SKIP`, 로그 폴더, 종료 코드)은 [ps-setup-module](../../.agents/skills/device-setup/references/ps-setup-module.md)과 [device-and-setup.md](../../docs/agent/rules/device-and-setup.md)를 따른다.
- `.ps1` 파일의 한글 주석은 UTF-8 BOM이 있을 때 허용한다 (공통 규칙 "주석은 한글" 적용). BOM 없는 파일과 `irm | iex`로 바로 실행하는 진입 스크립트는 PowerShell 5.1에서 한글이 깨지므로 ASCII만 사용한다.
- 기능 하나당 `scripts/setup-<기능>.ps1` 모듈 하나로 만들고, `devices/desktop/setup.ps1` 호출 한 줄과 해당 카테고리 문서(`devices/desktop/docs/setup-*.md`, 목차는 `devices/desktop/docs/README.md`)의 섹션을 함께 추가한다.
- 진입점(`setup.ps1`)은 각 단계를 `tools/silent-log/silent-log.ps1`의 `Invoke-Step`으로 실행하며, 관리자 권한 상승은 `setup.ps1`이 담당한다.
- Windows 공통 모듈(`git`, `vscode`, `winget`, `nodejs`, `opencode`)은 `devices/generic-windows/scripts/` 것을 호출한다. 수정 시 `titan-s260`·`thinkpad-s2-2g` 영향도 확인한다.
- desktop의 모든 AI 에이전트 전역 지침서(`~/silent_sdk/AGENTS.md` 참조)와 스킬 연결은 `scripts/lib-agent-rules.ps1` 한 곳에서만 관리하고, 각 에이전트 설치 스크립트 끝에서 자기 규칙만 적용한다 (설치 실패 시 미적용).
  - 현재 대상 12종: Claude Code · OpenClaw · OpenCode · Kilo · Codex · Gemini CLI · Cline CLI · Antigravity CLI · Hermes Agent · Kiro CLI · Devin CLI · Grok Build CLI. (Freebuff CLI 제외 근거는 `lib-agent-rules.ps1` 주석 참고)
  - 저장소 스킬(`.agents/skills/`)을 못 읽는 에이전트는 복사, Claude Code는 `~\.claude\skills` junction으로 연결한다.
- Claude Code 전역 설정(`~\.claude\settings.json`)은 직접 고치지 말고 `../../.claude/settings.template.json` + `scripts/setup-claude-settings.ps1`로만 반영한다.
- OpenClaw Gateway는 NAS(`ds218plus`)에서만 실행하고 desktop에는 Companion만 둔다. 전체 Setup의 OpenClaw 단계는 `scripts/setup-openclaw-remote.ps1` 하나뿐이며, 로컬 Gateway 스크립트(`setup-openclaw-gateway.ps1`, `setup-openclaw-companion.ps1`)는 실행하지 않는다 (삭제 여부 미결정).
- 애드온 등록 대상 정본 표는 [README.md § 애드온 등록 대상 정본](README.md#애드온-등록-대상-정본)을 따르고, 대상을 바꿀 때는 표를 먼저 고친다. (감지는 실행 파일 존재 기준: `scripts/lib-agent-detect.ps1`)
