# 4. AI 에이전트 · CLI · 공통 규칙 (22개 항목)

> `devices/desktop/README.md`에서 분리한 셋업 상세 문서입니다. 전체 설치·공통 안내는 [README.md](../README.md), 문서 목록은 [README.md](README.md)를 봅니다.

## OpenCode

- Setup: [../generic-windows/scripts/setup-opencode.ps1](../../generic-windows/scripts/setup-opencode.ps1) (Windows 공통 스크립트, 공식 독립 실행 파일 zip으로 OpenCode v2를 `~/.opencode/bin`에 설치, 기본 모델 `opencode/deepseek-v4.1-flash-free`, 실패 시 `opencode-runtime-fallback` 플러그인으로 `opencode/mimo-v2.6-flash-free` → `opencode/nemotron-3.5-super-vl-free` 순으로 전환. Node.js 불필요)
  - 다시 실행 시: v2 실행 파일과 PATH 등록이 있고, `~\.config\opencode\opencode.json`의 기본 모델과 플러그인, `~\.config\opencode\opencode-fallback.json`의 대체 모델이 모두 같고, Vaultwarden에 `GEMINI_API_KEY`가 있으면 사용자 환경 변수 값도 같을 때 건너뜀. 항목이 없으면 Gemini 키 확인은 건너뜀
- 텔레메트리: CLI에 제품 텔레메트리가 없어 끌 것이 없음. 세션 공유(`/share`)는 직접 실행할 때만 동작
- 설정: Vaultwarden 항목 `GEMINI_API_KEY` (Bitwarden CLI나 잠금 해제된 세션이 없거나 항목이 비어 있으면 경고 후 Gemini 연결만 생략하고 무료 모델은 계속 설정), `opencode run -m google/gemini-3.6-flash "..."`로 사용 (`gemini-3.8-flash`는 첫 응답까지 1~3분 걸려 대체 모델 플러그인의 30초 제한에 중단됨)
- 무료 `opencode/` 모델은 로그인 없이 사용 가능
- 설정 파일의 다른 항목은 그대로 둠
- 업데이트: 모듈 재실행 시 v2가 이미 있으면 건너뜀. 최신으로 올리려면 `~/.opencode/bin/opencode.exe`를 지우고 모듈 재실행


## Kilo CLI

- Setup: [generic-windows/scripts/setup-kilo-cli.ps1](../../generic-windows/scripts/setup-kilo-cli.ps1) ([Kilo Code CLI](https://kilo.ai/docs/code-with-ai/platforms/cli)를 npm `@kilocode/cli` 최신으로 설치. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `kilo` 명령이 있으면 건너뜀
- 텔레메트리: 제품 텔레메트리가 기본 켜짐. `~/.config/kilo/kilo.jsonc`의 `experimental.openTelemetry = false`로 끔 (파일을 고칠 수 없으면 사용자 환경 변수 `KILO_TELEMETRY_LEVEL=off`)
- 로그인·API 키는 설정하지 않음. 첫 실행에서 `/connect`로 계정 또는 모델 제공자를 연결
- 업데이트: `npm i -g --allow-scripts=@kilocode/cli @kilocode/cli@latest`


## Copilot CLI

- Setup: [generic-windows/scripts/setup-copilot-cli.ps1](../../generic-windows/scripts/setup-copilot-cli.ps1) ([GitHub Copilot CLI](https://github.com/features/copilot/)를 winget `GitHub.Copilot`으로 설치. PowerShell 7이 없으면 함께 설치)
  - 다시 실행 시: Copilot CLI와 PowerShell 7이 있으면 건너뜀
- 텔레메트리: `COPILOT_TELEMETRY_DISABLED=true` 사용자 환경 변수로 끔. 학습 옵트아웃은 [Copilot 설정](https://github.com/settings/copilot/features)에서 직접 끌 것
- 로그인: 첫 실행 때 대화형 터미널에서 `copilot` 실행 후 `/login`. SSH 세션은 자격 증명 저장소를 읽지 못해 헤드리스 실행이 안 됨
- 업데이트: `winget upgrade --id GitHub.Copilot -e`


<!--
## Gemini CLI

- Setup: [scripts/setup-gemini-cli.ps1](../scripts/setup-gemini-cli.ps1) ([Gemini CLI](https://github.com/google-gemini/gemini-cli)를 npm `@google/gemini-cli` 최신으로 설치. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `gemini` 명령이 있으면 건너뜀
- 텔레메트리: 익명 사용 통계가 기본 켜짐. `~/.gemini/settings.json`의 `privacy.usageStatisticsEnabled = false`로 끔
- 로그인·API 키는 설정하지 않음. 첫 실행에서 Google 계정으로 로그인하거나 API 키를 설정
- 업데이트: `npm i -g --allow-scripts=@google/gemini-cli @google/gemini-cli@latest`
-->

## Cline CLI

- Setup: [scripts/setup-cline-cli.ps1](../scripts/setup-cline-cli.ps1) ([Cline](https://cline.bot)을 npm `cline` 최신으로 설치. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `cline` 명령이 있으면 건너뜀
  - 기본 모델: 로그인된 경우 `cline-free/nemotron-3.5-super-vl`(무료), 1일 넘은 허브 데몬은 종료
- 텔레메트리: 오류·사용 보고가 기본 켜짐. `~/.cline/data/settings/global-settings.json`의 `telemetryOptOut = true`로 끔 (적용하려면 Cline 재시작)
- 로그인·API 키는 설정하지 않음. 첫 실행에서 모델 제공자를 연결
- 업데이트: `npm i -g --allow-scripts=cline cline@latest`


## Antigravity CLI

- Setup: [scripts/setup-antigravity-cli.ps1](../scripts/setup-antigravity-cli.ps1) ([Antigravity CLI](https://antigravity.google/docs/getting-started/) `agy`를 공식 설치 스크립트로 최신 설치. `%LOCALAPPDATA%\agy\bin`을 사용자 PATH에 추가)
  - 다시 실행 시: `agy` 명령이 있으면 건너뜀
- 텔레메트리: 개인 계정은 Enable Telemetry가 기본 켜짐. `~/.gemini/antigravity-cli/settings.json`의 `enableTelemetry = false`로 로컬 설정을 끔. 계정 쪽 선택이 우선할 수 있어 `/config`에서도 확인
- 로그인·API 키는 설정하지 않음. 첫 실행에서 Google 계정으로 로그인
- 업데이트: 백그라운드에서 자체 업데이트 (`AGY_CLI_DISABLE_AUTO_UPDATE=true`로 끌 수 있음)


## Freebuff CLI

- Setup: [scripts/setup-freebuff-cli.ps1](../scripts/setup-freebuff-cli.ps1) ([Freebuff](https://freebuff.com)를 npm `freebuff` 최신으로 설치. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `freebuff` 명령이 있으면 건너뜀
- 텔레메트리: 프롬프트·사용 데이터·광고 신호를 수집하고 공식 opt-out 설정이 없어 끌 수 없음
- 로그인·API 키는 설정하지 않음. 첫 실행 전에 `freebuff login`으로 로그인하고, 프로젝트 폴더에서 `freebuff` 실행
- 모델 사용량까지 무료이고 텍스트 광고로 비용을 충당함. 프롬프트가 광고 분석에 쓰일 수 있음
- 업데이트: `npm i -g freebuff@latest`


## Junie CLI

- Setup: [scripts/setup-junie-cli.ps1](../scripts/setup-junie-cli.ps1) ([Junie CLI](https://junie.jetbrains.com/)를 공식 설치 스크립트로 `%USERPROFILE%\.local\bin`에 설치하고 사용자 PATH에 추가)
  - 다시 실행 시: `junie` 명령과 사용자 PATH가 있으면 건너뜀. PATH만 빠졌으면 그 부분만 고침
- 텔레메트리: 익명 통계 공유를 `~/.junie/settings.json`의 `shareAnonymousStatistics = "false"`와 사용자 환경 변수 `JUNIE_SHARE_ANONYMOUS_STATISTICS=false`로 끔. 비영리 라이선스의 상세 데이터 수집은 별도 JetBrains 계정·IDE 설정(Settings > Data Sharing)이라 CLI로 끌 수 없음
- 계정은 설정하지 않음. 첫 실행 때 JetBrains 계정 또는 Junie API 키로 로그인하고, 프로젝트 폴더에서 `junie` 실행. 무료 Lite도 로그인 필요
- 업데이트: `junie update`


## Kiro CLI

- Setup: [scripts/setup-kiro-cli.ps1](../scripts/setup-kiro-cli.ps1) ([Kiro CLI](https://kiro.dev/docs/cli/setup/)를 공식 설치 스크립트로 `%LOCALAPPDATA%\Kiro-Cli`에 설치하고 시스템 PATH에 추가)
  - 다시 실행 시: `kiro-cli` 명령이 있으면 건너뜀
- 텔레메트리: 무료·개인 계정은 텔레메트리와 콘텐츠 공유가 기본 켜짐. `kiro-cli settings telemetry.enabled false`와 `kiro-cli settings codeWhisperer.shareCodeWhispererContentWithAWS false`로 끔
- 로그인·API 키는 설정하지 않음. 첫 실행 때 `kiro-cli login`으로 로그인하고, 프로젝트 폴더에서 `kiro-cli` 실행. 무료 월 50크레딧
- 업데이트: 이 단계를 다시 실행


## Devin CLI

- Setup: [scripts/setup-devin-cli.ps1](../scripts/setup-devin-cli.ps1) ([Devin CLI](https://docs.devin.ai/cli)를 공식 설치 스크립트로 `%LOCALAPPDATA%\devin\cli\bin`에 설치하고 사용자 PATH에 추가)
  - 다시 실행 시: `devin` 명령이 실제로 실행되고 사용자 PATH에 설치 폴더가 있으면 건너뜀. PATH만 빠졌으면 그 부분만 고침. 텔레메트리 설정과 공통 규칙은 건너뛸 때도 검사해 빠진 것만 복구
- 텔레메트리: OpenTelemetry 내보내기는 기본 꺼짐(사용자 설정에 수집기 주소를 넣어야 켜짐)이고, `%APPDATA%\devin\config.json`의 `otel.enabled = false`와 프롬프트·도구 내용 기록 끄기(`otel.disable_user_prompt_logging`, `otel.disable_tool_logging`)로 고정해 나중에 주소가 들어가도 프롬프트가 나가지 않게 함. 환경 변수만으로는 내보내기가 켜지지 않음. 그 밖의 사용 통계 옵트아웃은 공식 문서에 없어 미확인. 커밋·PR에 Devin 공동 작성자 줄이 붙지 않도록 `attribution = false`도 함께 넣음
- 학습: 무료 등급은 고객 데이터를 모델 학습에 쓸 수 있고 학습 끄기(Allow training)는 유료 등급 설정이라 여기서 끌 수 없음. 무료 계정으로는 비공개 코드에 쓰지 말 것
- 공식 설치 스크립트는 끝에 대화형 로그인 마법사(`devin setup`)를 실행하므로, 모듈이 그 한 줄만 빼고 실행함. 로그인·계정은 설정하지 않음. 첫 실행 때 `devin auth login`으로 로그인하고(`devin auth status`로 확인), 프로젝트 폴더에서 `devin` 실행. 무료 등급은 사용량 한도가 있고 양은 비공개
- 업데이트: 이 단계를 다시 실행


## Grok Build CLI

- Setup: [scripts/setup-grok-build-cli.ps1](../scripts/setup-grok-build-cli.ps1) ([Grok Build](https://grok.com/product/build) 터미널 에이전트(`grok` 명령)를 공식 설치 스크립트로 `%USERPROFILE%\.grok\bin`에 설치하고 사용자 PATH에 추가. Grok Build는 Cursor가 SpaceX에 인수된 뒤 2026-11-30에 바뀐 이름이며, 데스크톱 앱(옛 Cursor 에디터)은 설치하지 않음. 위쪽 cursor 단계 비활성은 그대로 둠)
  - 다시 실행 시: `grok` 명령이 실제로 실행되고 사용자 PATH에 설치 폴더가 있으면 건너뜀. PATH만 빠졌으면 그 부분만 고침. 텔레메트리 설정과 공통 규칙은 건너뛸 때도 검사해 빠진 것만 복구
- 텔레메트리: `%USERPROFILE%\.grok\config.toml`의 `[features] telemetry = false`, `feedback = false`, `[telemetry] trace_upload = false`, `mixpanel_enabled = false`로 끔
- 학습·보관: 코드 데이터 보관은 2026-07-12부터 기본 꺼짐이고, TUI에서 `/privacy opt-out`으로 코드 데이터 공유를 끌 수 있음. 계정 쪽 "Improve the model"(grok.com 설정의 Data)은 로그인 뒤 본인이 꺼야 하며 모듈에서 자동화되지 않음
- 로그인·계정은 설정하지 않음. 첫 실행 때 프로젝트 폴더에서 `grok`을 실행해 브라우저로 로그인하고, `/privacy`로 공유가 꺼져 있는지 확인. 무료 등급은 사용량 한도가 있고 양은 비공개
- 업데이트: 이 단계를 다시 실행

## Codex CLI

- Setup: [scripts/setup-codex-cli.ps1](../scripts/setup-codex-cli.ps1) ([Codex CLI](https://github.com/openai/codex)를 npm `@openai/codex` 최신으로 설치해 `codex` 명령으로 사용. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `codex` 명령이 있으면 설치는 건너뛰고, 아래 기본값과 텔레메트리만 확인해 빠진 것만 복구
  - 기본값
    - `approval_policy = "on-request"`: 위험한 명령만 실행 전에 승인받음. 평소 명령은 그냥 실행
    - `sandbox_mode = "workspace-write"`: 작업 폴더 안에서는 파일 수정 가능, 폴더 밖과 네트워크는 승인 필요
    - `[windows] sandbox = "elevated"`: Windows에서 관리자 권한 샌드박스 사용. 제한된 샌드박스보다 명령 실패가 적음
    - 모델: 지정하지 않음. Codex 기본 모델을 그대로 씀
- 텔레메트리: 사용 분석이 기본 켜짐. `~/.codex/config.toml`의 `[analytics] enabled = false`로 끔
- 로그인·API 키는 설정하지 않음. 첫 실행에서 OpenAI 계정으로 로그인
- 업데이트: `npm i -g @openai/codex@latest`



## ChatGPT (공식 앱)

- Setup: [scripts/setup-chatgpt.ps1](../scripts/setup-chatgpt.ps1) (OpenAI가 winget에 올린 `OpenAI.ChatGPT` 패키지(MSIX)를 설치. 패키지 이름은 `OpenAI.Codex`이며 ChatGPT 앱에 Codex가 합쳐진 배포본임)
  - 다시 실행 시: `OpenAI.Codex` 패키지가 있으면 건너뜀
- 텔레메트리·데이터: 로컬에서 끌 설정은 확인하지 못함. 모델 학습 사용은 계정 설정이라 이 단계에서 바꾸지 않음
- 첫 실행 때 시작 메뉴에서 ChatGPT를 열어 로그인함

## OpenClaw Companion (원격 Gateway 연결)

- Setup: [scripts/setup-openclaw-remote.ps1](../scripts/setup-openclaw-remote.ps1) (이 PC에는 Gateway·OpenClaw CLI를 설치하지 않음, 공식 GitHub 릴리스([openclaw-windows-node](https://github.com/openclaw/openclaw-windows-node))의 per-user EXE 설치, NAS의 원격 Gateway에 연결, 로컬 Gateway 자동 복구 끄기, 트레이 앱의 페어링 요청(operator, node)을 Gateway 장비에서 ssh로 승인)
  - 다시 실행 시: 트레이 앱이 있고, 원격 Gateway 연결이 활성 연결이고 token이 같고, 앱 설정의 Gateway 주소가 같고 로컬 자동 복구가 꺼져 있고, 그 연결의 기기가 Gateway에 operator·node로 페어링돼 있으면 건너뜀
- Gateway는 NAS(ds218plus)에서 실행됨 ([compose](../../ds218plus/projects/openclaw/compose.yaml)). desktop 전체 Setup의 OpenClaw 단계는 이 원격 연결 하나뿐임
- 설정: Vaultwarden 항목 `OPENCLAW_GATEWAY_URL`(NAS 내부망 주소 `ws://silent-nas.local:18789`, desktop은 집 내부망에서만 연결), `OPENCLAW_GATEWAY_TOKEN`, `OPENCLAW_GATEWAY_SSH` (필수), `OPENCLAW_GATEWAY_SSH_COMMAND` (선택; 없으면 `openclaw`, NAS는 `docker exec openclaw openclaw`). Bitwarden CLI나 잠금 해제된 세션이 없거나 필수 항목이 비어 있으면 경고 후 건너뜀
- Gateway 장비에 비밀번호 없이(ssh 키로) ssh 접속이 돼야 함 (Setup 중 페어링 승인에만 사용). 승인이 안 되면 NAS에서 `docker exec openclaw openclaw devices list`와 `docker exec openclaw openclaw nodes list`로 대기 요청을 확인해 직접 승인할 것
- 텔레메트리: 익명 기능 통계는 기본 꺼짐(opt-in)이라 끌 것이 없음. 일일 업데이트 확인 요청은 기본으로 나감
- 로컬 Gateway용 스크립트([scripts/setup-openclaw-gateway.ps1](../scripts/setup-openclaw-gateway.ps1), [scripts/setup-openclaw-companion.ps1](../scripts/setup-openclaw-companion.ps1))는 전체 Setup에서 실행하지 않음. 삭제 여부는 정해지지 않아 파일만 남겨 둠
  - `setup-openclaw-gateway.ps1`을 직접 실행하면 공식 설치 스크립트(`https://openclaw.ai/install.ps1`, `-NoOnboard`)로 Node.js(없을 때)와 OpenClaw CLI를 설치한 뒤 onboard·모델·키·Tailscale Serve를 설정함
  - 다시 실행 시: `openclaw` 명령, Gateway 예약 작업과 loopback 설정, 기본 모델과 fallback, Vaultwarden에 있는 OpenRouter·Gemini 키 설정, Tailscale Serve, chat completions 엔드포인트가 모두 갖춰져 있으면 건너뜀. 키 항목을 읽지 못하면 해당 제공자 인증만 생략하고 무료 모델 설정은 계속함


## Claude Code

- Setup: [scripts/setup-claude-code.ps1](../scripts/setup-claude-code.ps1) (공식 네이티브 설치 스크립트 `irm https://claude.ai/install.ps1 | iex` 방식, Node.js·npm 불필요)
  - 다시 실행 시: 네이티브 `~\.local\bin\claude.exe`가 실행되고 사용자 PATH에서 옛 npm 설치보다 앞에 있으면 건너뜀. PATH 순서만 어긋나면 그 부분만 고침

### Claude Code 전역 설정

- Setup: [scripts/setup-claude-settings.ps1](../scripts/setup-claude-settings.ps1) (원본 [../../.claude/settings.template.json](../../../.claude/settings.template.json)의 키를 `~\.claude\settings.json`에 넣음, 다른 키는 그대로 둠)
  - 다시 실행 시: 원본의 키가 모두 같은 값이고 `permissions.additionalDirectories`에 저장소 경로가 있으면 건너뜀
- 텔레메트리: 사용 지표와 오류 보고가 기본 켜짐. 원본 설정의 `env`에 `DISABLE_TELEMETRY=1`, `DISABLE_ERROR_REPORTING=1`을 넣어 끔 (사용자 `env` 값은 키 단위로 병합해 유지)
- 자동 모드: 원본 설정의 `env`에 `CLAUDE_CODE_AUTO_MODE_SERVER=0`을 넣어 서버 검사 대신 Claude Code 자체 분류기로 검사함. 텔레메트리를 끈 채 FreeLLMAPI 같은 비Claude 경로로 붙여도 자동 모드가 동작함 (2027-02-16부터 이 값은 무시됨)
- `settings.json`은 다른 파일을 불러올 수 없으므로 저장소의 원본을 고친 뒤 이 단계를 다시 실행해 반영함

| 설정 | 값 | 이유 (공통 규칙) |
| --- | --- | --- |
| `attribution` | `commit`, `pr` 모두 빈 값 | 커밋·PR에 AI 공동 작성자 줄을 넣지 않음 |
| `language` | `korean` | 답변과 질문은 한글 |
| `permissions.additionalDirectories` | 저장소 경로 (스크립트가 위치로 계산) | 다른 프로젝트에서도 이 저장소의 규칙·스킬을 묻지 않고 읽음 (편집은 권한 모드대로 물어봄) |
| `permissions.deny`·`ask` | 재귀 강제 삭제·강제 푸시 등 위험 명령 | 고정 패턴은 설정 규칙으로 막거나 확인을 받음. 사용자 규칙과 합쳐서 유지 |
| `hooks.PreToolUse` | [../_shared/hooks/claude-guard.py](../../_shared/hooks/claude-guard.py)와 그것이 import하는 [silent_log.py](../../_shared/hooks/silent_log.py)를 `~/.claude/hooks/`에 복사해 등록 | 명령 내용을 검사해 루트·홈 재귀 삭제와 강제 푸시는 차단, 그 밖의 재귀 삭제와 `git reset --hard`는 확인. 스크립트 오류 시 통과가 아니라 차단 |

- `settings.json`이 올바른 JSON이 아니면 덮어쓰지 않고 실패함


- 애드온 등록 대상은 [AGENTS.md](../AGENTS.md)의 정본 표를 따르고, 감지는 설정 폴더가 아니라 실행 파일 존재 기준입니다. 설정 폴더만 있고 실행 파일이 없으면 등록을 건너뛰고 경고를 남깁니다.


## Claude (공식 앱)

- Setup: [scripts/setup-claude.ps1](../scripts/setup-claude.ps1) (Anthropic이 winget에 올린 `Anthropic.Claude` 패키지를 사용자 단위로 설치. Claude Code CLI와는 다른 앱임)
  - 다시 실행 시: `%LOCALAPPDATA%\AnthropicClaude\Claude.exe`가 있으면 건너뜀
- 텔레메트리·데이터: 로컬에서 끌 설정은 확인하지 못함. 모델 학습 사용은 계정 설정이라 이 단계에서 바꾸지 않음
- 첫 실행 때 시작 메뉴에서 Claude를 열어 로그인함

## Muse (Meta 공식 앱)

- Setup: [scripts/setup-muse.ps1](../scripts/setup-muse.ps1) (Microsoft Store의 `Muse from Meta`를 winget으로 설치, 스토어 ID `9PPFK9B2FP5M`. 공식 배포 경로는 스토어뿐이며 다른 사이트의 설치 파일은 쓰지 않음)
  - 다시 실행 시: `Facebook.Muse` 패키지가 있으면 건너뜀
- 텔레메트리·데이터: 로컬에서 끌 설정은 확인하지 못함. 모델 학습 사용은 계정 설정(`Settings > Data controls > Help improve our AI models`)이라 이 단계에서 바꾸지 않음
- 첫 실행 때 시작 메뉴에서 Muse를 열어 로그인함

## muse-cli (비공식 터미널 클라이언트)

- Setup: [scripts/setup-muse-cli.ps1](../scripts/setup-muse-cli.ps1) ([nikships/muse-cli](https://github.com/nikships/muse-cli), MIT. 공식 Windows 설치 스크립트로 uv, PyPI의 `muse-cli` 명령, 에이전트 스킬, 전체 화면 앱용 Bun을 설치하고 앱은 열지 않음)
  - 다시 실행 시: `muse-cli` 명령과 `~\.agents\skills\muse-cli\SKILL.md`가 있고 아래 환경 변수가 맞으면 건너뜀
- 텔레메트리·데이터: 하루 한 번 PyPI에서 새 버전을 확인하는 기능이 있어 사용자 환경 변수 `MUSE_NO_UPDATE_CHECK=1`을 넣어 끔
- 로그인은 자동화하지 않음. 브라우저 로그인을 빌려 쓰는 방식이라 처음 한 번 `muse-cli auth export`를 손으로 실행함
- 업데이트: `muse-cli update`

## Pickle (공식 앱)

- Setup: [scripts/setup-pickle.ps1](../scripts/setup-pickle.ps1) (공식 사이트 [pickle.com](https://pickle.com)에서 현재 Windows용 `.msix` 링크를 읽어 `downloads.pickle.com`에서 받아 설치. 파일명에 버전이 들어가 버전을 고정하지 않음. Windows 11 24H2 이상 필요)
  - 다시 실행 시: `Pickle.Desktop` 패키지가 있으면 건너뜀
- 텔레메트리·데이터: 로컬에서 끌 설정은 확인하지 못해 이 단계에서 바꾸지 않음. 계정·데이터 설정은 앱 안에서 함
- 첫 실행 때 시작 메뉴에서 Pickle을 열어 로그인함
- 샌드박스: [scripts/setup-sandbox.ps1](../scripts/setup-sandbox.ps1) (Windows Sandbox 기능을 켜고, 열 때마다 샌드박스 안에 Pickle·Firefox·Muse를 자동 설치·실행하는 `tmp\sandbox\sandbox.wsb`를 준비함. Muse는 공용 `setup-winget.ps1`로 winget을 먼저 깔고 지역을 호스트와 같게 맞춘 뒤 `setup-muse.ps1`로 Store 앱을 설치함(샌드박스 기본 지역 '세계'는 Store 소스가 거부함). 단계별 결과는 `tmp\sandbox\install-steps.log`에 남음. 설치 파일은 `pickle.com/download/windows`에서 최신 `.msix`를 받아 씀. Firefox 프로필은 `tmp\sandbox\firefox-profile`에 남아 Pickle 구글 로그인 세션이 재사용됨(처음 한 번만 로그인, 프로필은 자격증명으로 취급). 기본 브라우저 변경은 UCPD가 막아 `MSEdgeHTM` 열기 명령을 Firefox로 덮어 http/https를 Firefox로 보냄. Muse 로그인은 매번 직접 함. 같은 계정이면 일일 사용량 한도는 본체와 공유함)
  - 다시 실행 시: 샌드박스 기능이 켜져 있고 설정 파일·`.msix`·로그인 자동 실행 예약 작업이 준비돼 있으면 건너뜀
  - 사용법: 로그인하면 샌드박스가 자동으로 열리고 Pickle·Firefox·Muse(Microsoft Store 공식 앱) 설치·실행이 자동 시작됨. Pickle 구글 로그인은 처음 한 번만 직접 하고, Muse 로그인은 매번 직접 함
  - 창 위치·크기: `.wsb`에는 창 위치 항목이 없어, 로그인 예약 작업이 실행 스크립트(`tmp\sandbox\open-sandbox.ps1`)로 샌드박스를 열고 창이 뜨면 설정대로 옮김(포커스 비방해). 설정은 `tmp\sandbox\window.json`이며 기본값은 `{"monitor": "primary", "position": "center", "widthRatio": 0.8, "heightRatio": 0.8}`임. `monitor`는 `"primary"`·모니터 번호·장치 이름, `position`은 `"center"`·`"left"`·`"right"`·`"top"`·`"bottom"` 또는 `x`/`y` 좌표, 크기는 `widthRatio`/`heightRatio`(작업 영역 대비 0~1 소수값) 또는 `width`/`height`(픽셀)를 씀. 좌표를 코드에 박지 않고 설정으로 뺀 범용 방식임. 설정 형식이 JSON인 이유는 PowerShell이 기본으로 읽을 수 있는 형식(JSON·XML·PSD1·CSV) 중 설정에 가장 맞기 때문이며, INI·YAML·JSONL은 기본으로 못 읽음(JSONL은 로그 기록용)

## Hermes Agent

- Setup: [scripts/setup-hermes-agent.ps1](../scripts/setup-hermes-agent.ps1) ([Hermes Agent](https://hermesagent.com)를 공식 설치 스크립트로 `%LOCALAPPDATA%\hermes`에 설치하고 `hermes` 명령을 사용자 PATH에 추가. 설정 마법사와 로그인 백그라운드 서비스는 건너뜀)
  - 다시 실행 시: `hermes` 명령과 사용자 PATH가 있으면 건너뜀. PATH만 빠졌으면 그 부분만 고침
- 텔레메트리: 공유 지표는 opt-in이라 첫 실행 때 "Share with Nous"를 물음. `telemetry.shared_metrics.enabled/send = false`와 `offer_version = 2`를 미리 넣어 묻지 않고 수집·전송도 끔 (`offer_version`이 없으면 옛 답으로 보고 한 번 더 물음)
- 기본 모델은 Nous Portal 무료 모델로 보장하고 계정은 설정하지 않음. Junie·Kilo·Freebuff를 Hermes 모델로 쓰는 `custom:agent-bridge` provider는 아래 Hermes agent-bridge 연결 단계가 등록함 (의존성: Python + Hermes Agent + Junie CLI + Kilo CLI + Freebuff CLI + agent-bridge middleware)
- 업데이트: `hermes update`

## Hermes Desktop

- Setup: [scripts/setup-hermes-desktop.ps1](../scripts/setup-hermes-desktop.ps1) (공식 Hermes Desktop MSIX 번들 1.1.1(패키지 버전 2026.8587.2368.0, `NousResearch.HermesBundled`)을 SHA-256 확인 후 설치. 앱에 포함된 `hermes` 명령과 CLI가 같은 `%LOCALAPPDATA%\hermes`를 공유. Windows 11 22H2(빌드 22621) 이상, x64/ARM64 필요. 다운로드 약 3.3GB, x64 설치 약 1.8GB, 시스템 드라이브 여유 8GB 이상 필요)
  - 다시 실행 시: 설치됨 + 버전이 목표 이상 + 앱 실행 파일과 포함된 `hermes --version`이 정상이면 건너뜀. 목표보다 새 버전이면 앱 자체 업데이트가 적용된 것으로 보고 건너뜀. 구버전이면 같은 번들로 갱신
  - Windows 11 22H2 미만이면 MSIX 앱을 공식 배포하지 않아 건너뜀. CLI는 `setup-hermes-agent.ps1`이 설치하며, 데스크톱 앱이 필요하면 공식 문서의 `install.ps1` 또는 WSL2 안내를 따름
- 중복 방지: Microsoft Store판 등 다른 Nous Research 패키지가 이미 있으면 패키지 식별자가 달라 중복 설치하지 않고 건너뜀. 해당 설치를 쓰거나 제거한 뒤 다시 실행
  - MSIX는 사용자별 설치이므로 전체 Setup을 앱을 사용할 같은 계정으로 실행
- 텔레메트리: 설치 프로그램은 로컬 텔레메트리 끄기 스위치를 노출하지 않음. 앱 안의 개인정보·분석 설정은 사용자가 조정. 이 모듈은 서명된 패키지를 설치만 하고 텔레메트리를 켜거나 끄지 않음
- 계정·모델: 설정하지 않음. 첫 실행에서 로그인/모델 설정
- 업데이트: 앱 내 업데이트(자동) 또는 `hermes update`(CLI). 이 모듈은 초기 버전을 1.1.1로 고정

## Hermes Mobile

- Setup: [scripts/setup-hermes-mobile.ps1](../scripts/setup-hermes-mobile.ps1) (아이폰·안드로이드 Hermes 앱이 desktop 게이트웨이에 내부망으로 붙게 웹 화면을 내부 IP에 묶고 `<컴퓨터이름>.local` hostname을 허용, 방화벽은 같은 내부망만 허용, 게이트웨이 로그인 자동 시작과 모바일 연결 플러그인 설치. 비밀번호가 없을 때만 터미널에서 입력받아 설정)
  - 다시 실행 시: 설정값·비밀번호·방화벽 규칙·플러그인·자동 시작이 갖춰지고 게이트웨이가 대화형 세션에서 hostname과 IP 양쪽 로그인 화면에 응답하면 건너뜀. 일부만 돼 있으면 빠진 부분만 고침
- 앱에서는 Connect to a Self-Hosted Server를 골라 `http://<컴퓨터이름>.local:9120` 입력. 내부망 HTTP라 집 밖에서는 닿지 않음
- SSH 같은 세션 0에서 실행하면 건너뜀. desktop 화면 세션에서 실행할 것
- 이름이 Hermes로 시작하고 TCP 9120을 모든 주소에 연 방화벽 규칙은 지움. 같은 내부망만 허용하는 규칙만 남김



## Hermes agent-bridge 연결

- Setup: [scripts/setup-hermes-agent-bridge.ps1](../scripts/setup-hermes-agent-bridge.ps1) (Hermes에서 Junie·Kilo·Freebuff를 `/model custom:agent-bridge:junie`·`custom:agent-bridge:kilo`·`custom:agent-bridge:freebuff`로 쓰게 연결. `tools/silent-hub/agent-bridge/config.json`의 localhost 포트·토큰·세 모델 활성화, `agent-bridge` 로그온 작업, Hermes `config.yaml`의 `providers.agent-bridge`와 `.env`의 `AGENT_BRIDGE_API_KEY`를 보장하고, 옛 이름 `custom:agent-relay` 등록과 옛 `.env` 키는 지움. 토큰 값은 출력하지 않고, 고치는 설정 파일은 백업함. 저장소 안 파일 백업은 토큰이 커밋되지 않게 `%LOCALAPPDATA%\silent-sdk\backups`에 둠. `providers.agent-bridge`와 `model_overrides.custom:agent-bridge` 블록은 표준 형태로 덮어씀)
  - 다시 실행 시: 위 값이 모두 맞고 middleware `/v1/models`에 `junie`·`kilo`·`freebuff`가 보이면 건너뜀. 빠진 부분만 복구하고, bridge 설정을 고치면 middleware를 재시작해 다시 확인함. `agent-bridge` 작업을 일부러 꺼 뒀으면 되살리지 않음
- 의존성: Python·Freebuff CLI·Kilo CLI·Hermes Agent·Junie CLI 단계 뒤에 실행함. 세 CLI 명령이 없으면 실패로 알리고, 로그인은 확인하지 않음. Freebuff 모델은 별도 freebuff-bridge(`127.0.0.1:7799`, [tools/silent-hub/agent-bridge/setup-freebuff-bridge.ps1](../../../tools/silent-hub/agent-bridge/setup-freebuff-bridge.ps1))도 떠 있어야 답함. 이 브리지 설치는 desktop 전체 셋업에 포함되지 않고, 작업이 이미 등록돼 켜져 있으면 이 단계가 멈춘 브리지를 다시 시작해 health를 확인함. 작업을 일부러 꺼 뒀으면 되살리지 않음
- 텔레메트리: 이 단계가 추가하는 수집은 없음. middleware는 `127.0.0.1`에만 바인딩하고 `usage.log`에 대화 본문과 토큰을 기록하지 않음
- 적용: provider를 고친 뒤에는 Hermes 게이트웨이·Desktop 앱을 재시작해야 새 이름이 보이고, 기존 방에서는 `/model custom:agent-bridge:junie` 등으로 모델을 다시 골라야 함
- 구조와 어댑터 설명: [tools/silent-hub/agent-bridge/README.md](../../../tools/silent-hub/agent-bridge/README.md)


## AI 에이전트 공통 규칙 연결

- Setup: [scripts/lib-agent-rules.ps1](../scripts/lib-agent-rules.ps1) (전용 단계 없음: 각 에이전트 설치 스크립트가 설치를 마치면 자기 전역 지침서에만 저장소 루트 [AGENTS.md](../../../AGENTS.md)를 따르라는 블록을 넣고, 지침서가 없으면 만듦. 설치가 실패하면 규칙을 적용하지 않음)
  - 다시 실행 시: 에이전트 설치 단계가 건너뜀(SKIP)이어도 규칙 블록·스킬 복사본·링크를 검사해 바뀐 것만 갱신하고, 바뀐 것이 있으면 SKIP으로 표시하지 않음. 설치된 에이전트의 지침서가 모두 AGENTS.md 경로를 담고 있고, OpenCode `opencode.json`의 `instructions`에도 경로가 있고, 공용 스킬 복사본이 저장소와 같고, `.claude/skills` 링크와 `~\.claude\skills\<스킬>` 링크가 모두 있으면 건너뜀. 빠진 곳에만 추가하고, 바뀐 스킬만 다시 복사
- 대상 (설정 폴더가 있는 에이전트만, 새 에이전트는 `lib-agent-rules.ps1`의 `$script:AgentRulesTable`에 한 줄 추가)

| 에이전트 | 지침서 | 연결 방식 |
| --- | --- | --- |
| Claude Code | `~\.claude\CLAUDE.md` | `@<경로>` 불러오기 (항상 읽힘) |
| OpenCode | `~\.config\opencode\AGENTS.md`, `~\.config\opencode\opencode.json` | 경로를 읽고 따르라는 문장 + `instructions`에 경로 추가 (항상 읽힘, AGENTS.md 안의 경로는 자동으로 읽지 않으므로) |
| Kilo | `~\.config\kilo\AGENTS.md` | 경로를 읽고 따르라는 문장 (전역 AGENTS.md를 자동으로 읽음) |
| OpenClaw | `<작업 폴더>\AGENTS.md` (기본 `~\.openclaw\workspace`) | 경로를 읽고 따르라는 문장 |
| Codex | `~\.codex\AGENTS.md` | 경로를 읽고 따르라는 문장 (전역 지침서로 자동으로 읽음) |
| Gemini CLI | `~\.gemini\GEMINI.md` | 경로를 읽고 따르라는 문장 (전역 지침서로 자동으로 읽음) |
| Cline CLI | `~\.agents\AGENTS.md` | 경로를 읽고 따르라는 문장 (Cline CLI가 읽는 전역 규칙 파일) |
| Antigravity CLI | `~\.gemini\AGENTS.md` | 경로를 읽고 따르라는 문장 (Antigravity가 읽는 전역 규칙 파일) |
| Hermes Agent | `%LOCALAPPDATA%\hermes\SOUL.md` (`HERMES_HOME`이 있으면 그 폴더) | 경로를 읽고 따르라는 문장 (매 실행 시 `SOUL.md`를 읽음) |
| Kiro CLI | `~\.kiro\steering\AGENTS.md` | 경로를 읽고 따르라는 문장 (전역 steering으로 항상 포함됨) |
| Devin CLI | `%APPDATA%\devin\AGENTS.md` | 경로를 읽고 따르라는 문장 (전역 규칙으로 자동으로 읽음) |
| Junie CLI | (별도 전역 `AGENTS.md` 연결 없음 — `.junie/` 및 `agent-bridge` 연동) | `tools/silent-hub/agent-bridge/` `junie` 어댑터 경유 |
| Freebuff | (별도 전역 `AGENTS.md` 연결 없음 — `Freebuff-OWUI` PTY 브리지) | `tools/silent-hub/agent-bridge/` `freebuff` 어댑터 경유 |
| Grok Build | (별도 전역 `AGENTS.md` 연결 없음 — `agent-bridge` `cli` 어댑터) | `tools/silent-hub/agent-bridge/` 경유 |
| DuckChat (`duck.ai`) | (로컬 CLI 래퍼 — 별도 전역 규칙 없음) | `agent-bridge` `cli` 어댑터 경유 (`agent-bridge/slack` / `agent-bridge/agentpeerchat`) |

- 전체 에이전트 통합표(무료 한도·리셋 시각·예약작업·데이터 학습·`as-is` 우선순위): [../../.agents/architecture/agent-free-quota-resets.md](../../../.agents/architecture/agent-free-quota-resets.md)
- 공용 자동 작업 재개(Auto-Resume) 알고리즘: [../../.agents/architecture/agent-auto-resume.md](../../../.agents/architecture/agent-auto-resume.md)
- 통합 중계기(`agent-bridge`) 어댑터 구조: [../../tools/silent-hub/agent-bridge/README.md](../../../tools/silent-hub/agent-bridge/README.md)

- 폴더 신뢰: 신뢰 확인 화면이 있는 에이전트는 홈 폴더를 신뢰 목록에 등록해 첫 실행 확인을 없앰 (`Set-AgentFolderTrust`). 대상은 Copilot CLI(`~\.copilot\config.json` `trustedFolders`), Gemini CLI(`~\.gemini\trustedFolders.json` `TRUST_FOLDER`), Antigravity CLI(`trustedWorkspaces`), Cline CLI(`~\.cline\data\settings\trusted-workspaces.json`), Codex(`~\.codex\config.toml` `trust_level`), Claude Code(`~\.claude.json` `hasTrustDialogAccepted`)이며, 다시 실행 시 등록 여부를 검사해 빠졌으면 복구하고 SKIP 판단에도 포함. Gemini·Copilot은 홈 등록으로 하위 폴더까지 신뢰되고, 나머지는 정확한 경로 단위라 홈에서 시작할 때만 적용됨. Kiro·Junie는 인증 마커 방식이라 자동 등록하지 않고, Devin·Grok Build는 저장 위치 미확인, OpenCode·Kilo·Hermes·OpenClaw·DuckChat은 신뢰 화면이 없음
- 지침서와 `opencode.json`의 기존 내용은 그대로 둠
- 스킬: 원본은 이 PC의 저장소 `.agents/skills` (git에 올리지 않음, OpenCode·Kilo·Codex·Gemini CLI가 저장소에서 바로 읽음). Claude Code용 `.claude/skills`는 이 폴더를 가리키는 링크(junction)로 만듦 (실제 폴더가 있으면 경고만 하고 그대로 둠). 이 폴더가 없으면 링크와 스킬 복사는 건너뜀. 저장소 밖에서 일하는 OpenClaw에는 공용 스킬(`oss-review`, `openclaw-ops`, `free-model-check`)을 `~\.openclaw\skills`로 복사 (공용 스킬 목록은 `lib-agent-rules.ps1`의 `$script:AgentRulesSharedSkills`)
  - 복사본에는 `.silent-sdk-managed` 표시 파일을 남기고, 목록에서 빠진 스킬은 이 표시가 있는 복사본만 지움 (다른 곳에서 설치한 스킬은 건드리지 않음)
  - 같은 이름인데 표시가 없는 스킬은 덮어쓰지 않고 경고만 표시 (지우면 다음 실행 때 저장소 스킬로 복사)
- 모든 프로젝트에서 저장소 스킬 쓰기: Claude Code 개인 스킬 폴더 `~\.claude\skills`에 저장소 스킬마다 `<스킬>` 링크(junction)를 만듦 (복사하지 않으므로 저장소에서 고치면 바로 반영)
  - 저장소에서 지운 스킬의 링크는 지움 (저장소 스킬 원본은 건드리지 않음). 다른 곳에서 설치한 스킬(예: opencli)은 그대로 둠
  - 같은 이름의 실제 폴더가 있으면 덮어쓰지 않고 경고만 표시
