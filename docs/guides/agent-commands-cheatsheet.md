# AI 에이전트 명령어 치트시트

> `silent_sdk`에 등록된 각 에이전트의 **설치 스크립트 · CLI 바이너리 · 헤드리스(단발) 실행 명령**을 한눈에 보는 문서다.
> 기준 출처: `tools/silent-hub/agent-bridge/config.example.json`, `devices/desktop/scripts/setup-*.ps1`, `docs/architecture/agent-profiles.md`.
>
> [!NOTE]
> 에이전트별 직책·담당은 [조직도 정본](../architecture/org-chart.md), 모델 특성·커넥터 지원은 [agent-profiles.md](../architecture/agent-profiles.md)를 본다.

## 1. CLI 에이전트 (헤드리스 단발 실행 · 릴레이 기준)

| 에이전트 | 실행 바이너리 | 헤드리스 단발 실행 예시 | 설치 스크립트 (`devices/desktop/scripts/`) | 비고 |
| --- | --- | --- | --- | --- |
| **Claude Code** | `claude` | `powershell -NoProfile -ExecutionPolicy Bypass -File %USERPROFILE%\silent_sdk\tools\claude-switch\claude-freellmapi.ps1 "{prompt}"` | `setup-claude-code.ps1` | FreeLLMAPI 래퍼 경유 (`tools/claude-switch/`) |
| **OpenCode** | `opencode` | `opencode run --auto "{prompt}"` | (`setup-opencode` 미등록 · 별도) | 기본 경로: `%USERPROFILE%\.opencode\bin\opencode.exe` |
| **Codex** | `codex` | `codex exec "{prompt}"` | `setup-codex-cli.ps1` | |
| **Gemini CLI** | `gemini` | `gemini -p "{prompt}"` | `setup-gemini-cli.ps1` | |
| **Cline** | `cline` (node) | `node %APPDATA%\npm\node_modules\cline\bin\cline --json --auto-approve true --cwd "{cwd}" "{prompt}"` | `setup-cline-cli.ps1` | SSH·파이프 실행 시 `< NUL`로 stdin 닫기 필수 |
| **Hermes** | `hermes` | `hermes -z "{prompt}"` | `setup-hermes-agent.ps1` | 기본 경로: `%LOCALAPPDATA%\hermes\bin\hermes.exe` |
| **Junie** | `junie` | `agent-bridge` `JunieAdapter` 경유 | `setup-junie-cli.ps1` | 공개 자료만 맡길 것 |
| **Kiro** | `kiro-cli` | `kiro-cli chat --no-interactive --trust-all-tools "{prompt}"` | `setup-kiro-cli.ps1` | 기본 경로: `%LOCALAPPDATA%\Kiro-Cli\kiro-cli.exe` |
| **Antigravity** | `agy` | `agy --dangerously-skip-permissions -p "{prompt}"` | `setup-antigravity-cli.ps1` | 기본 경로: `%LOCALAPPDATA%\agy\bin\agy.exe` |
| **Devin CLI** | `devin` | `devin --permission-mode dangerous -p "{prompt}"` | `setup-devin-cli.ps1` | 기본 경로: `%LOCALAPPDATA%\devin\cli\bin\devin.exe` |
| **Grok Build** | `grok` | `grok --always-approve -p "{prompt}"` | `setup-grok-build-cli.ps1` | 기본 경로: `%USERPROFILE%\.grok\bin\grok.exe` |
| **DuckChat** | `duckapi` | `duckapi --prompt "{prompt}"` | — | 기본 경로: `%LOCALAPPDATA%\Programs\duckapi\duckapi.exe` |
| **Aside** | `aside` | `aside --agent muse "{prompt}"` | `setup-aside.ps1` | 기본 경로: `%LOCALAPPDATA%\Aside\CLI\current\aside.exe` |
| **Kilo** | `kilo` | `agent-bridge` `KiloAdapter` 경유 | `devices/generic-windows/scripts/setup-kilo-cli.ps1` | 공용 Windows 모듈 |
| **Freebuff** | (어댑터) | `agent-bridge` `FreebuffAdapter` 경유 | `setup-freebuff-cli.ps1` | 계정당 활성 세션 3개 한도 주의 |
| **Reason CLI** | `reason` | `reason network <workspace>/<agent> "{prompt}" --timeout 300` | `setup-reason-network.ps1` | 진단: `reason whoami` · `reason network doctor` |
| **OpenClaw** | `openclaw` | (게이트웨이 데몬형) | `setup-openclaw-gateway.ps1` | 관련: `setup-openclaw-companion.ps1`, `setup-openclaw-remote.ps1` |

## 2. 공통 점검 · 주의사항

- **버전·PATH 확인**: `Get-Command <bin>` (Windows) / `command -v <bin>` (macOS·Linux) → `<bin> --version`
- **외부 CLI 헤드리스 호출 공통**: SSH나 파이프로 부를 때는 **stdin 닫기(`< NUL` 등)**와 **외부 타임아웃**을 같이 건다 ([device-and-setup.md §1](../../.silent/rules/device-and-setup.md#1-장비-작업-방식) · [TOOLS.md](../../TOOLS.md)).
- **자동 승인 플래그 주의**: `--auto-approve`, `--dangerously-skip-permissions`, `--trust-all-tools`, `--always-approve` 등은 `agent-bridge`의 격리된 호출 기준이며, 직접 실행할 때는 작업 디렉터리를 `~/silent_sdk`로 확인하고 사용한다.
- **클라우드·채팅 앱형 에이전트** (`Muse`, `Pickle`, `Plug and AI`): Discord `#hub-main` · Slack `#main-hub` · MCP(`remote-mcp`) · Reason Network로 호출한다.
- **`Muse` 호출 순서 (`muse_cli` 우선, `muse_send` 폴백)**: `Muse`에게 보내기·읽기는 헤드리스 `muse_cli`(remote-mcp 도구, 허용 하위 명령 `status`·`threads`·`history`·`send`·`search` 등)를 먼저 쓰고, `muse_cli`가 불가할 때(미설치·인증 만료·미지원 하위 명령·오류)만 GUI 자동화 `muse_send`·`muse_read`로 폴백한다. `muse-cli` 자체의 명령·API는 [muse-cli-api.md](muse-cli-api.md)가 정본이다.
