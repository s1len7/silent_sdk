> 이 파일의 규칙은 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (공통 규칙도 함께 읽고 따를 것)

## imac-27-2019 전용

- 대상: Apple iMac (Retina 5K, 27-inch, 2019), macOS Sequoia 15
- 이 장비는 `sudo` 권한을 받을 수 없음: 모든 모듈은 `sudo` 없이 사용자 권한으로 실행하고, 관리자 권한이 필요한 작업은 하지 말고 사용자에게 안내할 것
- 모듈은 `devices/imac-27-2019/scripts/setup_<기능>.sh`에 두고, `devices/imac-27-2019/setup.sh`의 `modules` 목록과 README.md에 함께 추가할 것
- 스크립트는 macOS 기본 bash 3.2에서도 동작하게 쓸 것 (연관 배열·`mapfile`·`${var,,}` 등 bash 4 이상 문법 금지)
- 공통 함수는 `scripts/lib.sh` 사용. 이미 설정돼 있으면 `skip_done "<메시지>"`로 종료 코드 3 반환
- 셸 프로필(`~/.zshrc` 등)은 사용자 확인 없이 수정하지 말고, 필요한 줄만 안내할 것
- 전역 지침서 규칙은 `scripts/lib_agent_rules.sh`에 두고, 각 에이전트 설치 스크립트 끝에서 자기 규칙만 적용함. 대상은 Claude Code, OpenCode, Kilo, Codex, Gemini CLI, Cline CLI, Antigravity CLI 7개. 새 에이전트를 추가하면 라이브러리의 대상 표와 설치 스크립트를 함께 갱신할 것. Freebuff·Hermes는 전역 지침서 경로를 공식 문서로 확인하기 전에는 넣지 말 것

## 애드온 등록 대상 정본

애드온 모듈이 어느 에이전트에 등록하는지의 정본 표다. 모듈을 고칠 때 이 표와 맞추고, 대상을 바꿀 때는 표를 먼저 고친다. 감지는 설정 폴더가 아니라 실행 파일 존재 기준이다(`scripts/lib.sh`의 `agent_exe_path`). 설정 폴더만 있고 실행 파일이 없으면 등록을 건너뛰고 경고를 남긴다.

| 애드온 | 등록 대상 | 비고 |
|---|---|---|
| Superpowers·Ponytail·Anthropic 스킬 | Claude Code, OpenCode, Kilo | 다른 에이전트용 플러그인·스킬 경로가 확인되지 않아 제외 |
| Humanizer·korean-humanizer·find-skills | 전역 `~/.agents/skills` | 에이전트별 등록 없음. 공용 스킬 폴더를 읽는 에이전트가 사용 |
| Claude Code Setup | Claude Code | Claude Code 전용 플러그인 |
| Chrome DevTools·Context7·Playwright MCP | Claude Code, OpenCode, Codex, Gemini CLI, Kilo | Cline·Antigravity·Kiro·Freebuff·Hermes는 MCP 등록 경로를 공식 문서로 확인하기 전에는 제외 |
| REA | REA CLI가 감지하는 에이전트 전체 | 감지·등록을 REA CLI에 위임 (`rea setup --all-detected`) |
| graphify | Claude Code, Codex, OpenCode, Kilo, Gemini CLI, Antigravity CLI, Cursor, Copilot, 공용 agents | graphify가 지원하는 hermes·kiro 플랫폼은 대상 확대라 별도 결정 후 추가 |
| agent-browser | 전역 스킬 (`-a '*'`), Claude Code 플러그인 | |
| OpenCLI | 없음 | 도구 설치와 전역 스킬만 |
| Reason Network | Claude Code, OpenCode, Codex, Gemini CLI, Kilo, Cline CLI | Antigravity CLI는 MCP 등록 미지원이라 경고 후 건너뜀 |
