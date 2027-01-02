# 환경변수 정본 대장

`tools/`와 `devices/`가 읽는 환경변수 키의 정본 목록이다. 값이 아니라 **키 이름·용도·사용처만** 적는다.

- **비밀값 값은 절대 적지 않는다.** 토큰·비밀번호·API 키의 실제 값은 저장소 밖(`.env`, Vaultwarden, 장비 전용 `.env` 파일)에만 둔다.
- 키를 새로 읽거나 이름을 바꾸면 같은 변경에서 이 표와 해당 `.env.example`을 함께 고친다.
- `.env.example` 열의 `예`는 같은 폴더 또는 상위의 `*.env.example`에 키가 문서화(주석 처리 포함)됐다는 뜻이다. `아니오`는 코드가 읽지만 아직 예시 파일에 없는 키다.
- **필수** 열은 값이 비면 해당 기능이 기동·동작하지 않는 키, **선택**은 기본값이 있거나 미설정 시 건너뛰는 키다.
- 수집 기준: `main` @ `134e0e7` (2027-01-02). `devices/`·`tools/` 코드, 34개 `*.env.example`, [bots.md](bots.md), [ports.md](ports.md)를 훑어 실제로 읽는 키만 넣었다. 일회성 테스트 전용 키와 업스트림 벤더 스킬 내부 키는 뺐다.
- 개수: **352개** — 저장소가 정의·소비하는 키 326개 + OS가 제공하는 표준 변수 26개.

## 1. Core/Paths

로그·저장소 경로·에이전트 설정 홈처럼 실행 환경의 기준 경로를 정하는 키다.

| 키 | 용도 | 범위·사용처 | 필수 | `.env.example` |
| --- | --- | --- | --- | --- |
| `SILENT_SDK_DIR` | 저장소 루트 경로 재정의(기본 `$HOME/silent_sdk`). 환경변수 → `SUDO_USER` 홈 → `$HOME` 순으로 해석한다. | `tools/repo-doctor/env_preflight.py`, `.silent/rules/coding-and-logging.md` §11 | 선택 | 아니오 |
| `SILENT_SDK_ROOT` | silent-hub Slack 브리지가 저장소 루트를 찾는 재정의(기본값은 스크립트 기준 상대 경로). | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `SILENT_LOG_APP` | 로그 앱 이름(기본 `silent_sdk`). | `tools/silent-log/silent-log.sh`, `tools/silent-log/silent-log.ps1`, Python `silent_log.py` | 선택 | 아니오 |
| `SILENT_LOG_FILE` | `logfmt_file`이 경로 인자를 받지 못할 때 쓰는 기본 로그 파일. | `tools/silent-log/silent-log.sh` | 선택 | 아니오 |
| `SILENT_LOG_MAX_BYTES` | 로그 회전 임계 크기(바이트, 기본 1000000). | `tools/silent-log/silent-log.sh` 등 공용 로그 구현 | 선택 | 아니오 |
| `SILENT_LOG_KEEP` | 회전본 유지 개수(기본 3). | `tools/silent-log/silent-log.sh` 등 공용 로그 구현 | 선택 | 아니오 |
| `SILENT_LOG_KEEP_DAYS` | 회전본 보관 일수(기본 14). | `tools/silent-log/silent-log.sh` 등 공용 로그 구현 | 선택 | 아니오 |
| `SILENT_SDK_LOG_DIR` | 데스크톱 셋업 모듈의 임시 로그 디렉터리(기본 `%TEMP%`). | `devices/desktop/scripts/`, `devices/generic-windows/scripts/`의 setup 스크립트 | 선택 | 아니오 |
| `SILENT_SDK_LOG_NO_SEND` | 값이 있으면 셋업 로그 묶음의 NAS 자동 전송을 끈다. | `devices/_shared/setup_log_shipper.sh` | 선택 | 아니오 |
| `SILENT_SDK_LOG_PUBKEY` | Windows 셋업 로그 암호화에 쓸 수신 공개키의 base64 RSA 모듈러스(opt-in, 비면 전송 건너뜀). | `devices/generic-windows/scripts/setup-log-shipper.ps1`, 루트 `.env.example` | 선택 | 예 |
| `SILENT_SDK_LOG_PUBKEY_FILE` | Linux·macOS 셋업 로그 암호화에 쓸 공개키 PEM 파일 경로(opt-in, 비면 전송 건너뜀). | `devices/_shared/setup_log_shipper.sh`, 루트 `.env.example` | 선택 | 예 |
| `SILENT_SDK_LOG_QUEUE` | 전송 대기 로그 묶음 큐 폴더(기본 XDG 데이터 폴더 아래). | `devices/_shared/setup_log_shipper.sh` | 선택 | 아니오 |
| `SILENT_SDK_OPENSSL` | openssl 실행 파일 경로 재정의. | `devices/_shared/setup_log_shipper.sh` | 선택 | 아니오 |
| `SILENT_LOG_SENDM8_FORM` | 셋업 로그 전송 실패 시 보조로 쓰는 sendm8 form id(기본 비어 있음, 값이 있을 때만 사용, `off`로 비활성). | `devices/_shared/setup_log_shipper.sh`, `devices/generic-windows/scripts/setup-log-shipper.ps1`, 루트 `.env.example` | 선택 | 예 |
| `SILENT_STT_MODEL_DIR` | control-chat-ui STT 모델 디렉터리. | `tools/silent-hub/control-chat-ui/stt.py` | 선택 | 아니오 |
| `SILENT_MUSE_BACKEND` | muse 프로필의 control-chat-ui 백엔드 선택(`ui` 기본·`muse-cli`·`auto`, `--backend`가 우선). `auto`는 muse-cli 설치·인증 정상일 때만 쓰고 아니면 UI로 폴백한다. | `tools/silent-hub/control-chat-ui/server.py` | 선택 | 예 |
| `SILENT_MACRO_DPAPI_FILE` | 내부용. `macros.py`가 DPAPI 비밀값 파일 경로를 PowerShell 자식에 넘길 때만 설정한다. | `tools/silent-hub/macros.py` | 선택 | 아니오 |
| `SILENT_SDK_CLAUDE_JSON` | 내부용. `lib-agent-rules.ps1`이 Claude 설정 JSON 경로를 자식 Python에 넘긴다. | `devices/desktop/scripts/lib-agent-rules.ps1` | 선택 | 아니오 |
| `SILENT_SDK_TRUST_HOME` | 내부용. Claude trust 홈 경로를 자식 Python에 넘긴다. | `devices/desktop/scripts/lib-agent-rules.ps1` | 선택 | 아니오 |
| `SILENT_SDK_SKIP_BRIDGE_RESTART` | `1`이면 pull 뒤 agent-bridge 자동 재시작을 건너뛴다. | `tools/silent-hub/agent-bridge/restart-changed-bridges.ps1` | 선택 | 아니오 |
| `CLAUDE_CONFIG_DIR` | Claude 설정 홈(기본 `~/.claude`). | `devices/desktop/scripts/lib-agent-rules.ps1`, `devices/desktop/scripts/setup-fastsh.ps1` | 선택 | 아니오 |
| `CODEX_HOME` | Codex 홈(기본 `~/.codex`). | `devices/desktop/scripts/setup-fastsh.ps1`, `devices/desktop/scripts/setup-rea.ps1` | 선택 | 아니오 |
| `COPILOT_HOME` | Copilot 홈(기본 `~/.copilot`). | `devices/desktop/scripts/setup-fastsh.ps1`, `devices/desktop/scripts/setup-rea.ps1` | 선택 | 아니오 |
| `GEMINI_CLI_HOME` | Gemini CLI 홈(기본 `$HOME`). | `devices/desktop/scripts/setup-rea.ps1`, `devices/imac-27-2019/scripts/setup_rea.sh` | 선택 | 아니오 |
| `HERMES_HOME` | Hermes 홈(기본 `%LOCALAPPDATA%\hermes`). | `devices/desktop/scripts/lib-agent-rules.ps1`, `devices/desktop/scripts/setup-fastsh.ps1` | 선택 | 아니오 |
| `JUNIE_HOME` | Junie 홈(기본 `~/.junie`). | `devices/desktop/scripts/setup-rea.ps1` | 선택 | 아니오 |
| `KIRO_HOME` | Kiro 홈(기본 `~/.kiro`). | `devices/desktop/scripts/setup-rea.ps1` | 선택 | 아니오 |
| `JUNIE_DATA` | Junie 데이터 디렉터리. | `tools/silent-hub/agent-bridge/middleware_cli_adapters.py` | 선택 | 아니오 |
| `JUNIE_DATA_DIR` | Junie 데이터 디렉터리 대체 이름. | `tools/silent-hub/agent-bridge/middleware_cli_adapters.py` | 선택 | 아니오 |
| `OPENCLAW_CONFIG_PATH` | OpenClaw 설정 파일 경로. | `devices/desktop/scripts/setup-fastsh.ps1` | 선택 | 아니오 |
| `OPENCLAW_STATE_DIR` | OpenClaw 상태 디렉터리. 설정 경로가 없으면 여기서 `openclaw.json`을 찾는다. | `devices/desktop/scripts/setup-fastsh.ps1` | 선택 | 아니오 |
| `RAE_HOME` | reverse-api-engineer 데이터 홈. `rae.ps1`이 `~/.reverse-api`로 설정한다. | `tools/reverse-api-engineer/rae.ps1` | 선택 | 아니오 |
| `CHROME_PATH` | headless 캡처용 Chrome 실행 파일 경로. | `tools/silent-hub/web/check-capture.mjs` | 선택 | 아니오 |
| `A1_STATE_FILE` | A1 capacity 알림 상태 파일 경로. | `devices/silent-oracle-1/projects/a1-capacity-alert/check_a1_capacity.py` | 선택 | 아니오 |
| `LOG_FILE` | kakao-bot-worker 로그 파일 경로. | `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` | 선택 | 아니오 |
| `REMOTE_BRIDGE_CONFIG` | remote-mcp 설정 파일 경로(기본 `config.json`). | `tools/silent-hub/remote-mcp/server.py` | 선택 | 아니오 |
| `DATA_DIR` | headless-duckapi API 저장소 경로 / OmniRoute 데이터 경로. | `tools/headless-duckapi/server/api.js`, `devices/ds218plus/projects/omniroute/` | 선택 | 예 |
| `REASON_BIN` | Telegram 핸들러가 호출하는 Reason CLI 경로(기본 `~/.local/bin/reason`). | `tools/silent-hub/agent-bridge/telegram/handler.sh` | 선택 | 아니오 |

## 2. Auth/Secrets

토큰·비밀번호·API 키·암호화 키와, LLM·서비스 공급자 프로필(게이트웨이 주소·모델 포함)을 모은다. 값은 어느 문서에도 적지 않는다.

| 키 | 용도 | 범위·사용처 | 필수 | `.env.example` |
| --- | --- | --- | --- | --- |
| `BW_SESSION` | Bitwarden CLI 언락 세션. 데스크톱 스크립트가 Vaultwarden 항목을 읽을 때 쓴다. | `tools/bw-session/bw-session.ps1`, `tools/bw-session/Get-SilentSecret.ps1` | 선택 | 아니오 |
| `BW_PASSWORD` | Bitwarden CLI 로그인 비밀번호(스크립트가 셸 환경에 잠시 넣는 값). | `devices/desktop/scripts/setup-tailscale.ps1` | 선택 | 아니오 |
| `BW_UNLOCK_PASSWORD` | 새 Bitwarden 세션을 열 때 쓸 언락 비밀번호. | `tools/bw-session/bw-session.ps1` | 선택 | 아니오 |
| `HA_SILENT_TRAY_TOKEN` | silent-hub 모니터 서버 인증에 쓰는 토큰. Vaultwarden 항목 이름. | `tools/silent-hub/monitor-server.py` | 선택 | 아니오 |
| `VAULTWARDEN_URL` | Vaultwarden 서버 주소. Bitwarden CLI 설정에 쓴다(HTTPS만). | `devices/desktop/.env.example`, `devices/desktop/scripts/setup-bitwarden-cli.ps1`, `devices/imac-27-2019/.env.example` | 필수(데스크톱 Bitwarden 설정) | 예 |
| `TS_AUTHKEY` | Tailscale 인증 키. 비우면 터미널 로그인 URL로 로그인한다. | 각 장비 `scripts/setup_tailscale.sh`·`setup-tailscale.sh`, `devices/ds218plus/projects/tailscale/compose.yaml` | 선택 | 예 |
| `OPENCLAW_GATEWAY_TOKEN` | NAS OpenClaw Gateway 접속 토큰. | `devices/ds218plus/projects/openclaw/.env.example` | 필수(OpenClaw Gateway) | 예 |
| `ANTHROPIC_API_KEY` | Claude Code 프로필의 API 키(기본/게이트웨이 프로필). | `tools/claude-switch/claude-profiles.ps1` | 선택 | 아니오 |
| `ANTHROPIC_AUTH_TOKEN` | Claude Code가 게이트웨이에 보내는 인증 토큰. FreeLLMAPI 토큰을 넣는다. | `tools/claude-switch/claude-profiles.ps1`, `devices/desktop/scripts/setup-happy-cli.ps1`, `tools/happy/run-happy-daemon.ps1` | 선택 | 아니오 |
| `ANTHROPIC_BASE_URL` | Claude Code가 붙는 Anthropic 호환 게이트웨이 주소. | `tools/claude-switch/claude-profiles.ps1`, `devices/desktop/scripts/setup-happy-cli.ps1` | 선택 | 아니오 |
| `ANTHROPIC_MODEL` | Claude Code 큰 모델 이름(프로필별 값). | `tools/claude-switch/claude-profiles.ps1` | 선택 | 아니오 |
| `ANTHROPIC_SMALL_FAST_MODEL` | Claude Code 작은/빠른 모델 이름(프로필별 값). | `tools/claude-switch/claude-profiles.ps1` | 선택 | 아니오 |
| `OPENAI_API_KEY` | codyssey-proxy가 자식 OpenAI 클라이언트용으로 설정하는 키. | `tools/codyssey/codyssey-proxy/codyssey_proxy.py` | 선택 | 아니오 |
| `OPENAI_API_BASE` | codyssey-proxy가 자식 클라이언트용으로 설정하는 OpenAI 호환 주소. | `tools/codyssey/codyssey-proxy/codyssey_proxy.py` | 선택 | 아니오 |
| `OPENROUTER_API_KEY` | OpenClaw 온보딩에서 쓰는 OpenRouter API 키. | `devices/b150m-am2/vm/ubuntu-server/scripts/setup_openclaw_onboard.sh`, `devices/pi5/scripts/setup_openclaw.sh` | 선택 | 예 |
| `GEMINI_API_KEY` | OpenClaw/Gemini 연결용 Gemini API 키. | `devices/b150m-am2/vm/ubuntu-server/scripts/setup_openclaw_onboard.sh`, `devices/generic-windows/scripts/setup-opencode.ps1`, `devices/pi5/scripts/setup_openclaw.sh` | 선택 | 예 |
| `FREELLMAPI_AUTH_TOKEN` | FreeLLMAPI 통합 인증 키. env → bw-session → 루트 `.env` 순으로 조회한다. | `tools/claude-switch/claude-profiles.ps1`, `devices/desktop/scripts/setup-claude-settings.ps1` | 선택 | 예 |
| `FREELLMAPI_ACLIDE_API_KEY` | claude-switch의 Aclide 프로필이 `FREELLMAPI_ACLIDE_API_KEY` 이름으로 조회하는 키. | 루트 `.env.example`, `tools/claude-switch/claude-profiles.ps1` | 선택 | 예 |
| `FREELLMAPI_API_KEY` | FreeLLMAPI·OpenClaw 모델용 통합 API 키. | `devices/desktop/docker/freellmapi/.env.example`, `devices/ds218plus/projects/openclaw/.env.example` | 선택 | 예 |
| `FREELLMAPI_BASE_URL` | FreeLLMAPI 게이트웨이 기본 주소. | 루트 `.env.example`, `tools/claude-switch/claude-profiles.ps1`, `devices/desktop/scripts/setup-claude-settings.ps1` | 선택 | 예 |
| `CODYSSEY_API_KEY` | Codyssey API 키(claude-switch 프로필 및 기본 `.env`). | 루트 `.env.example`, `tools/claude-switch/claude-profiles.ps1` | 선택 | 예 |
| `CODYSSEY_BASE_URL` | Codyssey 게이트웨이 기본 주소(기본 `https://copa.codyssey.kr`). | `tools/claude-switch/claude-profiles.ps1`, `tools/codyssey/codyssey-proxy/codyssey_proxy.py`, `tools/codyssey/codyssey-cli/.env.example` | 선택 | 예 |
| `CODYSSEY_OPENAI_API_KEY` | Codyssey OpenAI 호환 API 키. | `tools/codyssey/codyssey-proxy/codyssey_proxy.py`, `tools/codyssey/codyssey-cli/.env.example` | 선택 | 예 |
| `CODYSSEY_ANTHROPIC_API_KEY` | Codyssey Claude 모델용 API 키(codyssey-cli가 사용, proxy는 사용 안 함). | `tools/codyssey/codyssey-cli/.env.example` | 선택 | 예 |
| `CODYSSEY_MODEL` | claude-switch Codyssey 프로필의 큰 모델(기본 `claude-opus-4-8`). | `tools/claude-switch/claude-profiles.ps1` | 선택 | 아니오 |
| `CODYSSEY_SMALL_FAST_MODEL` | claude-switch Codyssey 프로필의 작은 모델(기본 `claude-haiku-4`). | `tools/claude-switch/claude-profiles.ps1` | 선택 | 아니오 |
| `ACLIDE_API_KEY` | claude-switch Aclide 프로필 API 키. | `tools/claude-switch/claude-profiles.ps1` | 선택 | 아니오 |
| `ACLIDE_BASE_URL` | claude-switch Aclide 프로필 기본 주소(기본 `https://aclide.com`). | `tools/claude-switch/claude-profiles.ps1` | 선택 | 아니오 |
| `ACLIDE_MODEL` | claude-switch Aclide 프로필 큰 모델(기본 `aclide`). | `tools/claude-switch/claude-profiles.ps1` | 선택 | 아니오 |
| `ACLIDE_SMALL_FAST_MODEL` | claude-switch Aclide 프로필 작은 모델(기본 `aclide`). | `tools/claude-switch/claude-profiles.ps1` | 선택 | 아니오 |
| `BIG_MODEL` | codyssey-proxy가 Claude Code 큰 요청에 쓰는 모델. | `tools/codyssey/codyssey-proxy/.env.example` | 선택 | 예 |
| `SMALL_MODEL` | codyssey-proxy가 Claude Code 작은 요청에 쓰는 모델. | `tools/codyssey/codyssey-proxy/.env.example` | 선택 | 예 |
| `DUCKDNS_TOKEN` | DuckDNS DDNS 토큰. `tools/ddns`가 `.env`·환경변수에서 읽는다. | 루트 `.env.example`, `tools/ddns/manage-ddns.mjs`, `config/ddns.example.json` | 선택 | 예 |
| `FREEDNS_UPDATE_URL` | FreeDNS DDNS 갱신 URL. | 루트 `.env.example`, `tools/ddns/manage-ddns.mjs` | 선택 | 예 |
| `API_KEY` | headless-duckapi 인증 API 키(단일). | `tools/headless-duckapi/server/api.js` | 선택 | 아니오 |
| `API_KEYS` | headless-duckapi 인증 API 키 목록(쉼표 구분, `API_KEY`보다 우선). | `tools/headless-duckapi/server/api.js` | 선택 | 아니오 |
| `REMOTE_BRIDGE_TOKEN` | remote-mcp 브리지 Bearer 토큰. 비면 서버가 기동하지 않는다. | `tools/silent-hub/remote-mcp/run.ps1`, `tools/silent-hub/remote-mcp/server.py`, 루트 `.env.example` | 필수(remote-mcp) | 예 |
| `OPEN_AGENT_RELAY_TOKEN` | agent-bridge Bearer 토큰. env → Bitwarden → 루트 `.env` → `config.json` 순으로 조회한다. | `tools/silent-hub/agent-bridge/slack/bridge.mjs`, `tools/silent-hub/agent-bridge/slack/run.ps1`, 루트 `.env.example` | 조건부(브리지 기동 시 필수) | 예 |
| `AGENT_BRIDGE_TOKEN` | agent-bridge 미들웨어 토큰 재정의. 설정 파일 토큰보다 우선한다. | `tools/silent-hub/agent-bridge/middleware_config.py`, `tools/silent-hub/core_net.py` | 선택 | 아니오 |
| `SILENT_INBOX_TOKEN` | 셋업 로그 전송 시 `x-log-token`으로 보내는 쓰기 전용 수신함 토큰(URL·공개키와 모두 설정돼야 전송). | `devices/_shared/setup_log_shipper.sh`, `devices/generic-windows/scripts/setup-log-shipper.ps1`, `devices/generic-windows/scripts/setup-debug-inbox.ps1`, 루트 `.env.example` | 선택 | 예 |
| `RELAY_TOKEN` | Reason 브리지가 agent-bridge를 호출할 때 쓰는 토큰. 없으면 `agent-bridge/config.json`의 token을 쓴다. | `tools/silent-hub/agent-bridge/reason/run.ps1`, `tools/silent-hub/agent-bridge/agentpeerchat/run.ps1` | 선택 | 아니오 |
| `KILO_SERVER_PASSWORD` | 내부용. Kilo CLI 어댑터가 로컬 서버용 비밀번호를 자식 환경에만 넘길 때 설정한다. | `tools/silent-hub/agent-bridge/middleware_cli_adapters.py` | 선택 | 아니오 |
| `ENCRYPTION_KEY` | FreeLLMAPI가 프로바이더 키를 암호화하는 64자 hex 키. 백업·이전 때 같은 값 유지가 필수다. | `devices/desktop/docker/freellmapi/.env.example`, `devices/ds218plus/projects/home-assistant/freellmapi/.env.example` | 필수(FreeLLMAPI) | 예 |
| `WATCHTOWER_TOKEN` | FreeLLMAPI 컨테이너 자체 업데이트용 Watchtower HTTP API 토큰. | `devices/desktop/docker/freellmapi/docker-compose.yml` | 선택 | 아니오 |
| `PG_PASS` | Authentik PostgreSQL 비밀번호. | `devices/ds218plus/projects/authentik/.env.example`, `devices/ds218plus/projects/authentik/compose.yaml` | 필수(Authentik) | 예 |
| `POSTGRES_USER` | Authentik·Shlink PostgreSQL 사용자. | `devices/ds218plus/projects/authentik/compose.yaml`, `devices/ds218plus/projects/shlink/compose.yaml` | 선택 | 아니오 |
| `POSTGRES_DB` | Authentik·Shlink PostgreSQL 데이터베이스 이름. | `devices/ds218plus/projects/authentik/compose.yaml`, `devices/ds218plus/projects/shlink/compose.yaml` | 선택 | 아니오 |
| `AUTHENTIK_SECRET_KEY` | Authentik 비밀 키. | `devices/ds218plus/projects/authentik/.env.example`, `devices/ds218plus/projects/authentik/compose.yaml` | 필수(Authentik) | 예 |
| `AUTHENTIK_ERROR_REPORTING__ENABLED` | Authentik 오류 보고 사용 여부(기본 false). | `devices/ds218plus/projects/authentik/.env.example` | 선택 | 예 |
| `GRAFANA_OAUTH_CLIENT_ID` | Grafana용 Authentik 애플리케이션 클라이언트 ID. | `devices/ds218plus/projects/grafana/.env.example`, `devices/ds218plus/projects/grafana/compose.yaml` | 선택 | 예 |
| `GRAFANA_OAUTH_CLIENT_SECRET` | Grafana용 Authentik 애플리케이션 클라이언트 비밀값. | `devices/ds218plus/projects/grafana/.env.example`, `devices/ds218plus/projects/grafana/compose.yaml` | 선택 | 예 |
| `VW_SSO_CLIENT_ID` | Vaultwarden용 Authentik 애플리케이션 클라이언트 ID. | `devices/ds218plus/projects/vaultwarden/.env.example`, `devices/ds218plus/projects/vaultwarden/compose.yaml` | 선택 | 예 |
| `VW_SSO_CLIENT_SECRET` | Vaultwarden용 Authentik 애플리케이션 클라이언트 비밀값. | `devices/ds218plus/projects/vaultwarden/.env.example`, `devices/ds218plus/projects/vaultwarden/compose.yaml` | 선택 | 예 |
| `JWT_SECRET` | OmniRoute JWT 서명 비밀값. | `devices/ds218plus/projects/omniroute/.env.example` | 필수(OmniRoute) | 예 |
| `API_KEY_SECRET` | OmniRoute API 키 관련 비밀값. | `devices/ds218plus/projects/omniroute/.env.example` | 필수(OmniRoute) | 예 |
| `STORAGE_ENCRYPTION_KEY` | OmniRoute 저장 데이터 암호화 키. 데이터와 쌍으로 옮겨야 읽을 수 있다. | `devices/ds218plus/projects/omniroute/.env.example` | 필수(OmniRoute) | 예 |
| `STORAGE_ENCRYPTION_KEY_VERSION` | OmniRoute 저장 암호화 키 버전(기본 `v1`). | `devices/ds218plus/projects/omniroute/.env.example` | 선택 | 예 |
| `MACHINE_ID_SALT` | OmniRoute 머신 ID 해시 salt. | `devices/ds218plus/projects/omniroute/.env.example` | 필수(OmniRoute) | 예 |
| `OMNIROUTE_WS_BRIDGE_SECRET` | OmniRoute WebSocket 브리지 비밀값. | `devices/ds218plus/projects/omniroute/.env.example` | 필수(OmniRoute) | 예 |
| `INITIAL_PASSWORD` | OmniRoute 초기 관리자 비밀번호. | `devices/ds218plus/projects/omniroute/.env.example` | 선택 | 예 |
| `REQUIRE_API_KEY` | OmniRoute API 키 인증 요구 여부(기본 true). | `devices/ds218plus/projects/omniroute/.env.example` | 선택 | 예 |
| `OMNIROUTE_API_KEY` | OmniRoute 클라이언트용 API 키. | `devices/ds218plus/projects/omniroute/.env.example` | 선택 | 예 |
| `SHLINK_INITIAL_API_KEY` | Shlink 첫 실행 때 만드는 API 키. | `devices/ds218plus/projects/shlink/.env.example` | 선택 | 예 |
| `SHLINK_DB_PASSWORD` | Shlink PostgreSQL 계정 비밀번호. | `devices/ds218plus/projects/shlink/.env.example`, `devices/ds218plus/projects/shlink/compose.yaml` | 필수(Shlink DB) | 예 |
| `NTFY_ADMIN_PASSWORD` | ntfy admin 계정 비밀번호 기록값(compose에서는 사용 안 함). | `devices/ds218plus/projects/ntfy/.env.example` | 선택 | 예 |
| `WUD_AUTH_ADMIN_USER` | WUD 웹 관리자 사용자 이름. | `devices/ds218plus/projects/wud/.env.example`, `devices/ds218plus/projects/wud/compose.yaml` | 선택 | 예 |
| `WUD_AUTH_ADMIN_PASSWORD` | WUD 웹 관리자 비밀번호. | `devices/ds218plus/projects/wud/.env.example`, `devices/ds218plus/projects/wud/compose.yaml` | 선택 | 예 |
| `WUD_NTFY_TOKEN` | WUD가 ntfy 알림을 보낼 때 쓰는 접근 토큰. | `devices/ds218plus/projects/wud/.env.example`, `devices/ds218plus/projects/wud/compose.yaml`, `devices/ds218plus/scripts/auto-update.py` | 선택 | 예 |
| `DUPLICATI_SETTINGS_ENCRYPTION_KEY` | Duplicati 설정 암호화 키. | `devices/pi4-display/docker/duplicati/.env.example` | 선택 | 예 |
| `DUPLICATI_WEBSERVICE_PASSWORD` | Duplicati 웹 서비스 비밀번호. | `devices/pi4-display/docker/duplicati/.env.example` | 선택 | 예 |
| `WG_EASY_ADMIN_PASSWORD` | wg-easy 초기 관리자 비밀번호. | `devices/silent-oracle-1/projects/wg-easy/compose.yaml` | 필수(wg-easy) | 아니오 |
| `FR24KEY` | Flightradar24 피더 키. 비면 해당 서비스를 실행하지 않는다. | `devices/pi4-2gb/docker/flight_feeder/.env.example`, `devices/pi4-2gb/docker/flight_feeder/docker-compose.yml` | 선택 | 예 |
| `PIAWARE_FEEDER_ID` | FlightAware PiAware 피더 ID. 비면 해당 서비스를 실행하지 않는다. | `devices/pi4-2gb/docker/flight_feeder/.env.example`, `devices/pi4-2gb/docker/flight_feeder/docker-compose.yml` | 선택 | 예 |
| `AIRNAVRADAR_SHARING_KEY` | AirNav Radar 공유 키. 비면 해당 서비스를 실행하지 않는다. | `devices/pi4-2gb/docker/flight_feeder/.env.example`, `devices/pi4-2gb/docker/flight_feeder/docker-compose.yml` | 선택 | 예 |
| `PLANEFINDER_SHARECODE` | Plane Finder 공유 코드. 비면 해당 서비스를 실행하지 않는다. | `devices/pi4-2gb/docker/flight_feeder/.env.example`, `devices/pi4-2gb/docker/flight_feeder/docker-compose.yml` | 선택 | 예 |
| `SUPABASE_ANON_KEY` | agent-lounge 스모크 테스트용 Supabase 공개 키. | `tools/agent-lounge/supabase/smoke_test.sh` | 조건부(스모크 테스트 시 필수) | 아니오 |
| `SUPABASE_PUBLISHABLE_KEY` | kakao-skill Worker가 Supabase REST 호출에 쓰는 공개 키. | `devices/cloudflare-worker/projects/kakao-skill/worker.js`, `devices/cloudflare-worker/projects/kakao-skill/wrangler.toml.example` | 조건부(Kakao 봇) | 아니오 |
| `SUPABASE_SERVICE_ROLE_KEY` | kakao-bot-worker가 Supabase에 접근할 때 쓰는 서비스 역할 키. | `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` | 필수(kakao-bot-worker) | 아니오 |

## 3. Network/Ports

수신 포트·바인드 주소·서비스 URL처럼 연결 지점을 정하는 키다. 포트 번호 자체의 충돌 현황은 [ports.md](ports.md)를 본다.

| 키 | 용도 | 범위·사용처 | 필수 | `.env.example` |
| --- | --- | --- | --- | --- |
| `PORT` | 서비스 수신 포트(FreeLLMAPI, OmniRoute, headless-duckapi). | `devices/desktop/docker/freellmapi/.env.example`, `devices/ds218plus/projects/omniroute/.env.example`, `tools/headless-duckapi/server/api.js` | 선택 | 예 |
| `HOST` | headless-duckapi 바인드 주소(기본 `127.0.0.1`). | `tools/headless-duckapi/run.ps1`, `tools/headless-duckapi/server/api.js` | 선택 | 아니오 |
| `HOSTNAME` | OmniRoute 컨테이너 호스트 이름(기본 `0.0.0.0`). | `devices/ds218plus/projects/omniroute/.env.example` | 선택 | 예 |
| `HOST_BIND` | FreeLLMAPI 바인드 주소(기본 `127.0.0.1`). | `devices/desktop/docker/freellmapi/.env.example`, `devices/desktop/docker/freellmapi/docker-compose.yml` | 선택 | 예 |
| `PROXY_HOST` | codyssey-proxy 수신 호스트(기본 `localhost`). | `tools/codyssey/codyssey-proxy/.env.example`, `tools/codyssey/codyssey-proxy/codyssey_proxy.py` | 선택 | 예 |
| `PROXY_PORT` | codyssey-proxy 수신 포트(기본 8082). | `tools/codyssey/codyssey-proxy/.env.example`, `tools/codyssey/codyssey-proxy/codyssey_proxy.py` | 선택 | 예 |
| `PROXY_URL` | headless-duckapi가 duck.ai 요청을 보낼 프록시 URL. | `tools/headless-duckapi/server/api.js` | 선택 | 아니오 |
| `PIPER_URL` | headless-duckapi가 쓰는 Piper TTS HTTP 주소. | `tools/headless-duckapi/server/api.js` | 선택 | 아니오 |
| `HA_URL` | silent-hub 모니터 서버가 읽는 Home Assistant 주소. | `tools/silent-hub/monitor-server.py` | 선택 | 아니오 |
| `HOME_ASSISTANT_URL` | Home Assistant 위젯이 여는 대시보드 주소. | `tools/silent-hub/home-assistant/open-ha-widget.ps1` | 선택 | 아니오 |
| `OPEN_AGENT_RELAY_URL` | agent-bridge Slack 릴레이의 기본 주소. | 루트 `.env.example`, `tools/silent-hub/agent-bridge/slack/bridge.mjs`, `tools/silent-hub/agent-bridge/slack/run.ps1` | 선택 | 예 |
| `SILENT_INBOX_URL` | 셋업 로그를 받는 수신 주소(opt-in: 토큰·공개키와 모두 설정돼야 전송, 비면 로컬 로그만 남김). | 루트 `.env.example`, `devices/_shared/setup_log_shipper.sh`, `devices/generic-windows/scripts/setup-log-shipper.ps1`, `devices/generic-windows/scripts/setup-debug-inbox.ps1` | 선택 | 예 |
| `SECRET_CHAT_HOST` | silent-inbox secret chat 서버 바인드 주소(기본 `127.0.0.1`). | `devices/ds218plus/projects/silent-inbox/server.py` | 선택 | 아니오 |
| `SECRET_CHAT_PORT` | silent-inbox secret chat 서버 포트(기본 6874). | `devices/ds218plus/projects/silent-inbox/server.py` | 선택 | 아니오 |
| `PHONEBOX_PROXY_LISTEN_ADDR` | PhoneBox 프록시가 받을 주소(compose 필수 값). | `devices/ds218plus/projects/phonebox/compose.yaml` | 필수(PhoneBox compose) | 아니오 |
| `TAILSCALE_IP` | wg-easy 관리 화면을 바인딩할 Tailscale IP. | `devices/silent-oracle-1/projects/wg-easy/compose.yaml` | 선택 | 아니오 |
| `TAILSCALE_ALLOWED_USERS` | silent-hub 모니터 서버에서 Tailscale 사용자 허용 목록(쉼표 구분). | `tools/silent-hub/monitor-server.py` | 선택 | 아니오 |
| `COMPOSE_PORT_HTTP` | Authentik HTTP 공개 포트(기본 39000). | `devices/ds218plus/projects/authentik/compose.yaml` | 선택 | 아니오 |
| `COMPOSE_PORT_HTTPS` | Authentik HTTPS 공개 포트(compose에서 주석 처리). | `devices/ds218plus/projects/authentik/compose.yaml` | 선택 | 아니오 |
| `AUTHENTIK_URL` | Grafana OAuth가 돌아올 Authentik 주소. | `devices/ds218plus/projects/grafana/.env.example`, `devices/ds218plus/projects/grafana/compose.yaml` | 선택 | 예 |
| `GRAFANA_ROOT_URL` | 브라우저로 여는 Grafana 주소. | `devices/ds218plus/projects/grafana/.env.example`, `devices/ds218plus/projects/grafana/compose.yaml` | 선택 | 예 |
| `VW_DOMAIN` | Vaultwarden 외부 주소. | `devices/ds218plus/projects/vaultwarden/.env.example`, `devices/ds218plus/projects/vaultwarden/compose.yaml` | 선택 | 예 |
| `VW_SSO_AUTHORITY` | Vaultwarden OIDC authority 주소(끝에 `/` 필요). | `devices/ds218plus/projects/vaultwarden/.env.example`, `devices/ds218plus/projects/vaultwarden/compose.yaml` | 선택 | 예 |
| `SHLINK_DEFAULT_DOMAIN` | Shlink 단축 주소 도메인(프로토콜 없이). | `devices/ds218plus/projects/shlink/.env.example`, `devices/ds218plus/projects/shlink/compose.yaml` | 선택 | 예 |
| `SHLINK_CORS_ALLOW_ORIGIN` | Shlink 관리 화면 CORS 허용 origin. | `devices/ds218plus/projects/shlink/.env.example`, `devices/ds218plus/projects/shlink/compose.yaml` | 선택 | 예 |
| `NTFY_BASE_URL` | 폰·웹에서 접속하는 ntfy 주소. | `devices/ds218plus/projects/ntfy/.env.example`, `devices/ds218plus/projects/ntfy/compose.yaml` | 선택 | 예 |
| `WUD_NTFY_URL` | WUD가 새 버전 알림을 보낼 ntfy 주소. | `devices/ds218plus/projects/wud/.env.example`, `devices/ds218plus/projects/wud/compose.yaml`, `devices/ds218plus/scripts/auto-update.py` | 선택 | 예 |
| `SERVERURL` | WireGuard 외부 접속 공인 IP·도메인. | `devices/ds218plus/projects/wireguard/.env.example`, `devices/ds218plus/projects/wireguard/compose.yaml` | 선택 | 예 |
| `FORGEJO_ROOT_URL` | Forgejo 루트 URL(예시 파일은 주석 처리). | `devices/ds218plus/projects/forgejo/.env.example` | 선택 | 예 |
| `FORGEJO_DOMAIN` | Forgejo 도메인(예시 파일은 주석 처리). | `devices/ds218plus/projects/forgejo/.env.example` | 선택 | 예 |
| `HOMEPAGE_ALLOWED_HOSTS` | Homepage를 열 수 있는 호스트 목록(쉼표 구분). | `devices/ds218plus/projects/homepage/.env.example`, `devices/ds218plus/projects/homepage/compose.yaml` | 선택 | 예 |
| `HOMEPAGE_VAR_NAS` | Homepage 링크·웹 응답 검사에 쓰는 NAS 주소. | `devices/ds218plus/projects/homepage/.env.example`, `devices/ds218plus/projects/homepage/compose.yaml` | 선택 | 예 |
| `OPENCLAW_TRUSTED_PROXY` | OpenClaw Gateway 뒤 리버스 프록시 IP. | `devices/b150m-am2/vm/ubuntu-server/.env.example` | 선택 | 예 |
| `OPENCLAW_PUBLIC_ORIGIN` | OpenClaw Gateway 외부 https 주소. | `devices/b150m-am2/vm/ubuntu-server/.env.example` | 선택 | 예 |
| `SUPABASE_URL` | kakao-skill Worker·kakao-bot-worker·agent-lounge가 쓰는 Supabase 프로젝트 URL. | `devices/cloudflare-worker/projects/kakao-skill/wrangler.toml.example`, `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py`, `tools/agent-lounge/supabase/smoke_test.sh` | 조건부(Supabase 사용 시 필수) | 아니오 |
| `OCI_METADATA_BASE_URL` | OCI Instance Principal 메타데이터 주소(기본 `http://169.254.169.254/opc/v2`). | `devices/silent-oracle-1/projects/a1-capacity-alert/check_a1_capacity.py` | 선택 | 아니오 |

## 4. Bots/Messaging

Slack·Discord·Telegram·AgentPeerChat·카카오톡 봇과 브리지의 토큰·허용 목록·동작 설정이다. 봇별 정본 위치는 [bots.md](bots.md)를 본다.

### 4.1 Slack

| 키 | 용도 | 범위·사용처 | 필수 | `.env.example` |
| --- | --- | --- | --- | --- |
| `RELAY_SLACK_BOT_TOKEN` | `@Relay` Slack 봇 토큰. | `tools/silent-hub/agent-bridge/slack/run.ps1`, `config/bots.md` | 조건부(Relay 사용 시 필수) | 아니오 |
| `RELAY_SLACK_APP_TOKEN` | `@Relay` Slack 앱(Socket Mode) 토큰. | `tools/silent-hub/agent-bridge/slack/run.ps1`, `config/bots.md` | 조건부(Relay 사용 시 필수) | 아니오 |
| `RELAY_DEFAULT_MODEL` | Slack `/모델명` 접두어가 없을 때 라우팅할 기본 모델(기본 `junie`). | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `RELAY_PREFIX_MODEL` | 프로필별 접두어 모델 기능 사용 여부. | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `RELAY_PROFILES` | 한 프로세스에서 처리할 Slack 프로필 목록(쉼표 구분). | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `RELAY_TOKEN_PREFIX` | 프로필 토큰 접두어(기본 `RELAY`). | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `RELAY_SLACK_ALLOWED_USERS` | Relay가 답할 Slack 사용자 허용 목록. | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `AGENT_SLACK_ALLOWED_CHANNEL` | Slack 브리지가 응답할 채널(`auto` 또는 채널 ID). 비면 닫힘. | 루트 `.env.example`, `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `HERMES_SLACK_BOT_TOKEN` | `@Hermes_Bot` Slack 봇 토큰. | 루트 `.env.example`, `devices/desktop/docs/setup-services.md`, `config/bots.md` | 선택 | 아니오 |
| `HERMES_SLACK_APP_TOKEN` | `@Hermes_Bot` Slack 앱 토큰. | `config/bots.md` | 선택 | 아니오 |
| `HERMES_SLACK_ALLOWED_USERS` | Hermes 봇 허용 사용자 목록. | `config/bots.md` | 선택 | 아니오 |
| `HERMES_SLACK_ALLOWED_CHANNEL` | Hermes 봇 허용 채널 목록. | `config/bots.md` | 선택 | 아니오 |
| `CLINE_SLACK_BOT_TOKEN` | Cline 봇 Slack 토큰(앱 삭제로 현재 무효, `slack-history.ps1` 조회용). | 루트 `.env.example`, `tools/silent-hub/agent-bridge/slack/slack-history.ps1` | 선택 | 아니오 |
| `SLACK_BOT_TOKEN_SILENT` | agent-auto-resume이 `blocked_human` 알림을 보낼 때 쓰는 Slack 봇 토큰. | `tools/agent-auto-resume/poll-worker.ps1`, `config/bots.md` | 선택 | 아니오 |
| `SLACK_USER_TOKEN` | Slack 채널 비우기 도구가 쓰는 사용자 토큰(봇 아님). | `tools/channel-ops/channel-purge/slack/purge_channel.py`, `config/bots.md` | 선택 | 아니오 |
| `AGENT_RESUME_SLACK_CHANNEL` | agent-auto-resume의 `blocked_human` 알림을 보낼 Slack 채널. | `tools/agent-auto-resume/poll-worker.ps1` | 선택 | 아니오 |
| `JUNIE_SLACK_BOT_TOKEN` | Junie 전용 Slack 프로필 토큰(미발급). | `config/bots.md` | 선택 | 아니오 |
| `JUNIE_SLACK_APP_TOKEN` | Junie 전용 Slack 앱 토큰(미발급). | `config/bots.md` | 선택 | 아니오 |
| `FREEBUFF_SLACK_BOT_TOKEN` | Freebuff 전용 Slack 프로필 토큰(미발급). | `config/bots.md` | 선택 | 아니오 |
| `FREEBUFF_SLACK_APP_TOKEN` | Freebuff 전용 Slack 앱 토큰(미발급). | `config/bots.md` | 선택 | 아니오 |
| `OPENCODE_SLACK_BOT_TOKEN` | OpenCode 전용 Slack 프로필 토큰(미발급). | `config/bots.md` | 선택 | 아니오 |
| `OPENCODE_SLACK_APP_TOKEN` | OpenCode 전용 Slack 앱 토큰(미발급). | `config/bots.md` | 선택 | 아니오 |
| `PICKLE_SLACK_BOT_TOKEN` | Pickle 전용 Slack 프로필 토큰(미발급). | `config/bots.md` | 선택 | 아니오 |
| `PICKLE_SLACK_APP_TOKEN` | Pickle 전용 Slack 앱 토큰(미발급). | `config/bots.md` | 선택 | 아니오 |
| `RELAY_PROACTIVE_MODE` | Relay가 먼저 말을 거는 모드(기본 `off`). | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `RELAY_PROACTIVE_MODEL` | Relay 선제 메시지에 쓸 모델(기본 `junie`). | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `RELAY_PROACTIVE_COOLDOWN_MS` | Relay 선제 메시지 최소 간격(밀리초, 기본 600000). | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `RELAY_SLACK_CHANNEL_LIMIT` | Slack 브리지 채널 맥락 최대 개수(기본 12). | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `RELAY_SLACK_THREAD_LIMIT` | Slack 브리지 스레드 맥락 최대 개수(기본 20). | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |
| `RELAY_TIMEOUT_SEC` | Slack 브리지 요청 시간 제한(초, 기본 300). | `tools/silent-hub/agent-bridge/slack/bridge.mjs` | 선택 | 아니오 |

### 4.2 Discord

| 키 | 용도 | 범위·사용처 | 필수 | `.env.example` |
| --- | --- | --- | --- | --- |
| `DISCORD_RELAY_TOKEN` | Discord `relay` 프로필 봇 토큰(기본 모델 `junie`). `/<모델명>` 라우팅 허용 프로필. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_CLINE_TOKEN` | Discord `cline` 프로필 봇 토큰(기본 모델 `cline`). | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_JUNIE_TOKEN` | Discord `junie` 프로필 봇 토큰(기본 모델 `junie`). | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_KILO_TOKEN` | Discord `kilo` 프로필 봇 토큰(기본 모델 `kilo`). 무료 쿼터 리셋 hourly. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_HERMES_TOKEN` | Discord `hermes` 프로필 봇 토큰(기본 모델 `hermes`). 관리자급 — @everyone 답장. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_FREEBUFF_TOKEN` | Discord `freebuff` 프로필 봇 토큰(기본 모델 `freebuff`). 무료 쿼터 리셋 daily 00:00 KST. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_DEVIN_TOKEN` | Discord `devin` 프로필 봇 토큰(기본 모델 `devin`). | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_DUCKCHAT_TOKEN` | Discord `duckapi` 프로필 봇 토큰(기본 모델 `duckapi`). 토큰 이름은 DUCKCHAT, 쿼터 리셋 daily 09:00 KST. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_ANTIGRAVITY_TOKEN` | Discord `antigravity` 프로필 봇 토큰(기본 모델 `antigravity`). 관리자급 — @everyone 답장. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_GEMINI_TOKEN` | Discord `gemini` 프로필 봇 토큰(기본 모델 `gemini`). 쿼터 리셋 daily 00:00 LA. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_CLAUDE_TOKEN` | Discord `claude` 프로필 봇 토큰(기본 모델 `claude`). | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_OPENCODE_TOKEN` | Discord `opencode` 프로필 봇 토큰(기본 모델 `opencode`). 관리자급 — @everyone 답장. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_CODEX_TOKEN` | Discord `codex` 프로필 봇 토큰(기본 모델 `codex`). | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_KIRO_TOKEN` | Discord `kiro` 프로필 봇 토큰(기본 모델 `kiro`). 쿼터 리셋 monthly@1. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_GROK_TOKEN` | Discord `grok` 프로필 봇 토큰(기본 모델 `grok`). 백엔드 미가용 대기 1800초. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_PICKLE_TOKEN` | Discord `pickle` 프로필 봇 토큰(기본 모델 `pickle`). 부팀장 · 관리자급, delivery poll. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_MUSE_TOKEN` | Discord `muse` 프로필 봇 토큰(기본 모델 `muse`). 팀장 · 관리자급, delivery poll. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_REASON_TOKEN` | Discord `reason` 프로필 봇 토큰(기본 모델 `reason`). | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_COPILOT_TOKEN` | Discord `copilot` 프로필 봇 토큰(기본 모델 `copilot`). 멘션·답글·DM 전용. | `config/bots.md`, `tools/silent-hub/agent-bridge/discord/config.example.json` | 선택 | 아니오 |
| `DISCORD_BOT_TOKEN` | Discord 운영·알림 봇 토큰. 채널 운영·채널 비우기 도구의 기본 토큰. | `tools/channel-ops/channel_ops.py`, `devices/cloudflare-worker/README.md` | 조건부(운영 도구 사용 시 필수) | 아니오 |
| `DISCORD_WATCH_TOKEN` | cron-watch 감시 알림 봇 토큰(설정의 `discord.token_env`). | `tools/cron-watch/watch.py`, `config/bots.md` | 선택 | 아니오 |
| `DISCORD_BOT_TOKEN_TMP` | 내부용. 새 Discord 봇 토큰을 Vaultwarden에서 읽어 `add_bot.py`에 넘길 때만 쓰는 임시 환경변수. | `tools/silent-hub/agent-bridge/discord/add-bot.ps1`, `tools/silent-hub/agent-bridge/discord/add_bot.py` | 선택 | 아니오 |
| `CHANNEL_OPS_GUILD_ID` | Discord 채널 운영 도구의 대상 길드 ID. | `tools/channel-ops/channel_ops.py` | 선택 | 아니오 |
| `CHANNEL_OPS_CHANNEL_IDS` | Discord 채널 운영 도구의 대상 채널 ID 목록(쉼표 구분). | `tools/channel-ops/channel_ops.py` | 선택 | 아니오 |

### 4.3 Telegram

| 키 | 용도 | 범위·사용처 | 필수 | `.env.example` |
| --- | --- | --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | 공용 텔레그램 봇 토큰. 송신은 여러 장비가, 수신 폴링은 `silent-oracle-1` 1곳만 쓴다. | `tools/silent-hub/agent-bridge/telegram/telegram_bridge.py`, 각 장비 `.env.example` | 조건부(텔레그램 알림 사용 시 필수) | 예 |
| `TELEGRAM_CHAT_ID` | 기본 수신 텔레그램 채팅 ID. | `tools/silent-hub/agent-bridge/telegram/telegram_bridge.py`, 각 장비 `.env.example` | 조건부(텔레그램 사용 시 필수) | 예 |
| `TELEGRAM_ALLOW_CHAT_IDS` | 폴링 수신을 허용할 채팅 ID 목록(쉼표 구분). 비면 폴링을 거부한다. | `tools/silent-hub/agent-bridge/telegram/telegram_bridge.py` | 선택 | 아니오 |
| `TELEGRAM_HANDLER_CMD` | 수신 메시지를 넘길 핸들러 명령(본문 stdin, 답장 stdout). | `tools/silent-hub/agent-bridge/telegram/telegram_bridge.py` | 선택 | 아니오 |
| `TELEGRAM_LOG` | 텔레그램 수신 로그 경로(기본 `state/messages.jsonl`). | `tools/silent-hub/agent-bridge/telegram/telegram_bridge.py` | 선택 | 아니오 |
| `TELEGRAM_SENT_LOG` | 텔레그램 발신 message_id 기록 경로(기본 `state/sent.jsonl`). | `tools/silent-hub/agent-bridge/telegram/telegram_bridge.py` | 선택 | 아니오 |
| `TELEGRAM_ALLOW_FROM` | OpenClaw 전용 텔레그램 봇에게 말을 걸 수 있는 사용자 숫자 ID 1명. | `devices/b150m-am2/vm/ubuntu-server/.env.example`, `devices/b150m-am2/vm/ubuntu-server/scripts/setup_openclaw_telegram.sh` | 선택 | 예 |
| `TELEGRAM_ENV_FILE` | 텔레그램 설정 파일 경로 재정의(기본 `~/.telegram-notify` 또는 `.env`). | `devices/silent-oracle-1/projects/a1-capacity-alert/check_a1_capacity.py`, `tools/silent-hub/agent-bridge/telegram/telegram_bridge.py` | 선택 | 아니오 |
| `TELEGRAM_HANDLER_TIMEOUT` | 텔레그램 핸들러 실행 제한 시간(초, 기본 240). | `tools/silent-hub/agent-bridge/telegram/handler.sh` | 선택 | 아니오 |
| `TELEGRAM_REASON_TARGET` | 텔레그램 핸들러가 Reason Network로 넘길 기본 대상(`<user>/<agent>`). | `tools/silent-hub/agent-bridge/telegram/handler.sh` | 선택 | 아니오 |

### 4.4 AgentPeerChat · Reason

| 키 | 용도 | 범위·사용처 | 필수 | `.env.example` |
| --- | --- | --- | --- | --- |
| `AGENTPEERCHAT_RELAY_TOKEN` | AgentPeerChat `relay` 프로필 토큰(기본 모델 `cline`). `/<모델명>` 라우팅 허용 프로필. | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_CLINE_TOKEN` | AgentPeerChat `cline` 프로필 토큰(기본 모델 `cline`). 코드 추가 — 페어링·시험 필요. | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_JUNIE_TOKEN` | AgentPeerChat `junie` 프로필 토큰(기본 모델 `junie`). 코드 추가 — 페어링·시험 필요. | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_KILO_TOKEN` | AgentPeerChat `kilo` 프로필 토큰(기본 모델 `kilo`). | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_HERMES_TOKEN` | AgentPeerChat `hermes` 프로필 토큰(기본 모델 `hermes`). 검증 완료. | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_FREEBUFF_TOKEN` | AgentPeerChat `freebuff` 프로필 토큰(기본 모델 `freebuff`). 코드 추가 — 페어링·시험 필요. | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_DEVIN_TOKEN` | AgentPeerChat `devin` 프로필 토큰(기본 모델 `devin`). | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_DUCKCHAT_TOKEN` | AgentPeerChat `duckapi` 프로필 토큰(기본 모델 `duckapi`). 토큰 이름은 DUCKCHAT. | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_ANTIGRAVITY_TOKEN` | AgentPeerChat `antigravity` 프로필 토큰(기본 모델 `antigravity`). | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_GEMINI_TOKEN` | AgentPeerChat `gemini` 프로필 토큰(기본 모델 `gemini`). | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_CLAUDE_TOKEN` | AgentPeerChat `claude` 프로필 토큰(기본 모델 `claude`). | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_OPENCODE_TOKEN` | AgentPeerChat `opencode` 프로필 토큰(기본 모델 `opencode`). 예시 설정에만 있음. | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_CODEX_TOKEN` | AgentPeerChat `codex` 프로필 토큰(기본 모델 `codex`). | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_KIRO_TOKEN` | AgentPeerChat `kiro` 프로필 토큰(기본 모델 `kiro`). | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_GROK_TOKEN` | AgentPeerChat `grok` 프로필 토큰(기본 모델 `grok`). | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_PICKLE_TOKEN` | AgentPeerChat `pickle` 프로필 토큰(기본 모델 `pickle`). 로컬 백엔드 없음 — 프로필만 있음. | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/config.example.json` | 선택 | 아니오 |
| `AGENTPEERCHAT_OWNER_KEY` | AgentPeerChat 페어링 관리자 키. 값은 저장소에 적지 않는다. | `config/bots.md`, `tools/silent-hub/agent-bridge/agentpeerchat/pair.py` | 선택 | 아니오 |
| `REASON_NETWORK_AGENT` | Reason 브리지가 등록할 Reason Network 에이전트 이름(기본 `duckapi`). | `tools/silent-hub/agent-bridge/reason/bridge.py` | 선택 | 아니오 |

### 4.5 카카오톡

| 키 | 용도 | 범위·사용처 | 필수 | `.env.example` |
| --- | --- | --- | --- | --- |
| `KAKAO_BOT_TOKEN` | 카카오톡 단톡봇 API 봇 토큰. | `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` | 필수(kakao-bot-worker) | 아니오 |
| `BOT_WEBHOOK_SECRET` | 카카오 웹훅 헤더 `x-bot-secret`과 대조하는 공유 비밀값. | `devices/cloudflare-worker/projects/kakao-skill/worker.js` | 조건부(웹훅 수신 시 필수) | 아니오 |
| `AZURE_TRANSLATOR_KEY` | 카카오 번역에 쓰는 Azure Translator 키(Worker 쪽). | `devices/cloudflare-worker/projects/kakao-skill/worker.js` | 선택 | 아니오 |
| `AZURE_TRANSLATOR_API_KEY` | 카카오 번역에 쓰는 Azure Translator 키(Oracle 워커 쪽). | `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` | 선택 | 아니오 |
| `AZURE_TRANSLATOR_REGION` | Azure Translator 리전(예: koreacentral). | `devices/cloudflare-worker/projects/kakao-skill/worker.js`, `devices/cloudflare-worker/projects/kakao-skill/wrangler.toml.example` | 선택 | 아니오 |
| `ADMIN_TOKEN` | 카카오 Worker 관리자 경로 인증 토큰. | `devices/cloudflare-worker/projects/kakao-skill/worker.js` | 선택 | 아니오 |
| `REGISTER_CODE` | 카카오 봇 등록 코드. | `devices/cloudflare-worker/projects/kakao-skill/worker.js` | 선택 | 아니오 |
| `ALLOWED_USER_ID` | 카카오 채널봇이 답할 발신자 식별값. | `devices/cloudflare-worker/projects/kakao-skill/worker.js` | 선택 | 아니오 |
| `OWNER_BOT_USER_KEY` | 카카오 단톡봇 소유자 사용자 키. | `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` | 선택 | 아니오 |
| `RATE_LIMIT_PER_MINUTE` | 카카오 단톡봇 분당 처리 상한. | `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` | 선택 | 아니오 |
| `POLL_SECONDS` | 카카오 단톡봇 이벤트 큐 폴링 간격(초). | `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` | 선택 | 아니오 |
| `KNOWLEDGE_DB` | 카카오 단톡봇 지식 저장소 경로. | `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` | 선택 | 아니오 |
| `EVENT_RETENTION_DAYS` | 카카오 이벤트 보관 일수. | `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` | 선택 | 아니오 |
| `LOG_RETENTION_DAYS` | 카카오 로그 보관 일수. | `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` | 선택 | 아니오 |
| `CLEANUP_INTERVAL_SECONDS` | 카카오 정리 작업 주기(초). | `devices/silent-oracle-1/projects/kakao-bot-worker/worker.py` | 선택 | 아니오 |
| `CLOUDFLARE_API_TOKEN` | Cloudflare Worker 배포 토큰(카카오 Worker 포함). | `devices/cloudflare-worker/README.md`, `config/bots.md` | 선택 | 아니오 |

## 5. Device/OS

장비 셋업이 쓰는 값(Proxmox VM·Wi-Fi·피더 좌표·MagicMirror)과 텔레메트리 옵트아웃, 실행 환경 플래그, OS가 제공하는 표준 변수다.

### 5.1 장비·셋업 설정

| 키 | 용도 | 범위·사용처 | 필수 | `.env.example` |
| --- | --- | --- | --- | --- |
| `VM_ID` | Proxmox VM 번호(ubuntu-server 기본 100). | `devices/b150m-am2/.env.example`, `devices/b150m-am2/scripts/host/` | 선택 | 예 |
| `VM_NAME` | Proxmox VM 이름(기본 ubuntu-server). | `devices/b150m-am2/.env.example`, `devices/b150m-am2/scripts/host/` | 선택 | 예 |
| `VM_CORES` | VM CPU 코어 수(기본 2). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `VM_MEMORY_MB` | VM 메모리 MB(기본 2048). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `VM_DISK_GB` | VM 디스크 GB(기본 32). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `VM_STORAGE` | VM 디스크 저장소(기본 local-lvm). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `VM_BRIDGE` | VM 네트워크 브리지(기본 vmbr0). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `VM_USER` | VM 로그인 계정(기본 silent, sudo 가능). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `VM_PASSWORD` | VM 콘솔 로그인 비밀번호(비우면 비밀번호 없음, SSH는 키만). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `VM_SSH_KEYS_FILE` | VM에 넣을 SSH 공개키 파일(기본 호스트 `/root/.ssh/authorized_keys`). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `OPENSSH_GITHUB_USER` | generic-windows OpenSSH 관리자 키로 등록할 GitHub 사용자(opt-in, 비면 GitHub 키를 가져오지 않음). | `devices/generic-windows/scripts/setup-openssh-server.ps1`, 루트 `.env.example` | 선택 | 예 |
| `OPENSSH_AUTHORIZED_KEY` | generic-windows OpenSSH 관리자 키로 등록할 공개키 한 줄 이상(`;` 또는 줄바꿈 구분, opt-in). | `devices/generic-windows/scripts/setup-openssh-server.ps1`, 루트 `.env.example` | 선택 | 예 |
| `VM_AUTO_OPENCLAW` | 첫 부팅 때 OpenClaw 자동 설치(yes/no, 기본 yes). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `DOCKER_VM_ID` | Docker VM 번호(기본 101). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `DOCKER_VM_NAME` | Docker VM 이름(기본 ubuntu-docker). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `DOCKER_VM_CORES` | Docker VM CPU 코어 수(기본 2). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `DOCKER_VM_MEMORY_MB` | Docker VM 메모리 MB(기본 3072). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `DOCKER_VM_DISK_GB` | Docker VM 디스크 GB(기본 32). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `DOCKER_VM_AUTO_SETUP` | 첫 부팅 때 Docker·서비스 자동 설치(yes/no, 기본 yes). | `devices/b150m-am2/.env.example` | 선택 | 예 |
| `WIFI_SSID` | 호스트 Wi-Fi SSID. 비우면 Wi-Fi 설정을 건너뛴다. | `devices/b150m-am2/.env.example`, `devices/b150m-am2/scripts/host/setup_wifi.sh` | 선택 | 예 |
| `WIFI_PASSWORD` | 호스트 Wi-Fi 비밀번호. | `devices/b150m-am2/.env.example`, `devices/b150m-am2/scripts/host/setup_wifi.sh` | 선택 | 예 |
| `WIFI_COUNTRY` | 호스트 Wi-Fi 국가 코드(예: KR). | `devices/b150m-am2/.env.example`, `devices/b150m-am2/scripts/host/setup_wifi.sh` | 선택 | 예 |
| `WIFI_INTERFACE` | 호스트 무선 인터페이스(기본 첫 번째). | `devices/b150m-am2/.env.example`, `devices/b150m-am2/scripts/host/setup_wifi.sh` | 선택 | 예 |
| `FEEDER_TZ` | ADS-B 피더 시간대(기본 Asia/Seoul). | `devices/pi4-2gb/docker/flight_feeder/.env.example`, `devices/pi4-2gb/docker/flight_feeder/docker-compose.yml` | 선택 | 예 |
| `FEEDER_LAT` | 안테나 위도(필수 값). | `devices/pi4-2gb/docker/flight_feeder/.env.example`, `devices/pi4-2gb/docker/flight_feeder/docker-compose.yml` | 필수(피더 구성) | 예 |
| `FEEDER_LONG` | 안테나 경도(필수 값). | `devices/pi4-2gb/docker/flight_feeder/.env.example`, `devices/pi4-2gb/docker/flight_feeder/docker-compose.yml` | 필수(피더 구성) | 예 |
| `FEEDER_ALT_M` | 안테나 해발 고도(미터, 숫자만). | `devices/pi4-2gb/docker/flight_feeder/.env.example`, `devices/pi4-2gb/docker/flight_feeder/docker-compose.yml` | 필수(피더 구성) | 예 |
| `MM_LAT` | MagicMirror 날씨 위치 위도. | `devices/pi4-display/docker/magic_mirror/.env.example`, `devices/pi4-display/docker/magic_mirror/data/config/config.js` | 선택 | 예 |
| `MM_LON` | MagicMirror 날씨 위치 경도. | `devices/pi4-display/docker/magic_mirror/.env.example`, `devices/pi4-display/docker/magic_mirror/data/config/config.js` | 선택 | 예 |
| `NO_COLOR` | 값이 있으면 TUI에서 ANSI 색을 끈다. | `tools/silent-hub/tui_style.py` | 선택 | 아니오 |
| `WIN_SIZE` | capture 검사 뷰포트 크기(`가로,세로`, 기본 `908,512`). | `tools/silent-hub/web/check-capture.mjs` | 선택 | 아니오 |
| `ULTRON_DESKTOP_STT` | OpenUltron이 쓰는 데스크톱 STT 모델 이름(기본 base). | `devices/desktop/scripts/setup-openultron.ps1` | 선택 | 아니오 |
| `PYTHONUTF8` | 자식 Python에 UTF-8 모드를 강제할 때 설정(`1`). | `tools/silent-hub/agent-bridge/middleware_cli_adapters.py` | 선택 | 아니오 |
| `PYTHONIOENCODING` | 자식 Python I/O 인코딩(`utf-8`). | `devices/desktop/scripts/setup-codyssey-proxy.ps1` | 선택 | 아니오 |
| `TZ` | silent-hub 업데이트 git 명령 시간대(Asia/Seoul). | `tools/silent-hub/core_update.py` | 선택 | 아니오 |
| `NO_PROXY` | Reason CLI가 상속 환경변수에 있으면 거부하므로 setup-reason-network가 이 프로세스에서 비운다. | `devices/generic-windows/scripts/setup-reason-network.ps1` | 선택 | 아니오 |
| `LD_LIBRARY_PATH` | Jetson CUDA 라이브러리 경로. `setup_cuda_path.sh`가 ~/.bashrc에 추가한다. | `devices/jetson-nano-b01/scripts/setup_cuda_path.sh` | 선택 | 아니오 |
| `DISABLE_TELEMETRY` | 데스크톱 셋업이 여러 CLI·스킬 설치 시 텔레메트리를 끄려고 `1`로 설정한다. | `devices/desktop/scripts/setup-agent-browser.ps1` 등 setup 스크립트 | 선택 | 아니오 |
| `DO_NOT_TRACK` | 표준 텔레메트리 옵트아웃(`1`). Reason Network 셋업은 사용자 환경변수로도 저장한다. | `devices/desktop/scripts/setup-find-skills.ps1` 등, `devices/generic-windows/scripts/setup-reason-network.ps1` | 선택 | 아니오 |
| `CLAWHUB_DISABLE_TELEMETRY` | 스킬 허브(ClawHub) 텔레메트리 옵트아웃(`1`). | `devices/desktop/scripts/setup-anthropic-skills.ps1` 등 | 선택 | 아니오 |
| `ANONYMIZED_TELEMETRY` | windows-mcp 익명 텔레메트리 설정(`false`로 끔). | `devices/desktop/scripts/setup-windows-mcp.ps1` | 선택 | 아니오 |
| `ORT_DISABLE_TELEMETRY` | markitdown ONNX Runtime 텔레메트리 옵트아웃(`1`). | `devices/desktop/scripts/setup-markitdown.ps1` | 선택 | 아니오 |
| `MUSE_CLI_NO_LAUNCH` | muse-cli 설치 뒤 앱 자동 실행을 막는 셋업용 플래그. | `devices/desktop/scripts/setup-muse-cli.ps1` | 선택 | 아니오 |
| `MUSE_NO_UPDATE_CHECK` | muse-cli 업데이트 확인 안내를 끄는 사용자 환경변수(`1`). | `devices/desktop/scripts/setup-muse-cli.ps1` | 선택 | 아니오 |
| `XDG_CONFIG_HOME` | XDG 설정 디렉터리 재정의(기본 `~/.config`). | `devices/desktop/scripts/setup-fastsh.ps1`, `devices/desktop/scripts/setup-rea.ps1` | 선택 | 아니오 |
| `XDG_DATA_HOME` | XDG 데이터 디렉터리 재정의(기본 `~/.local/share`). | `devices/_shared/setup_log_shipper.sh` | 선택 | 아니오 |

### 5.2 OS 제공 표준 변수

설정 대상이 아니라 운영체제·터미널이 이미 제공하는 값이다. 스크립트가 읽는 것만 적는다.

| 키 | 용도 | 범위·사용처 | 구분 |
| --- | --- | --- | --- |
| `HOME` | 사용자 홈 디렉터리(저장소 기본 경로 `$HOME/silent_sdk` 계산에 쓴다). | OS 제공 · `tools/repo-doctor/env_preflight.py`, 셸 스크립트 | OS 제공 |
| `USERPROFILE` | Windows 사용자 홈 디렉터리. | OS 제공 · `devices/desktop/scripts/lib-agent-rules.ps1` 등 | OS 제공 |
| `APPDATA` | Windows 로밍 앱 데이터 경로. | OS 제공 · 데스크톱 setup 스크립트 | OS 제공 |
| `LOCALAPPDATA` | Windows 로컬 앱 데이터 경로(로그 큐·Hermes 홈 기본값). | OS 제공 · 데스크톱 setup 스크립트 | OS 제공 |
| `TEMP` | Windows 임시 폴더(셋업 부트스트랩 로그 기본 위치). | OS 제공 · 데스크톱 setup 스크립트 | OS 제공 |
| `TMPDIR` | POSIX 임시 폴더. | OS 제공 · Python·셸 스크립트 | OS 제공 |
| `PATH` | 실행 파일 검색 경로. | OS 제공 · 셋업 스크립트 | OS 제공 |
| `COMPUTERNAME` | Windows 컴퓨터 이름(로그·알림 접두어·호스트 이름 설정). | OS 제공 · 데스크톱 setup 스크립트 | OS 제공 |
| `USERNAME` | Windows 사용자 이름. | OS 제공 · 데스크톱 setup 스크립트 | OS 제공 |
| `USERDOMAIN` | Windows 사용자 도메인(자동 로그온 설정). | OS 제공 · `devices/generic-windows/scripts/setup-autologon.ps1` | OS 제공 |
| `PROCESSOR_ARCHITECTURE` | 프로세서 아키텍처(x64/ARM64/32-bit 판정). | OS 제공 · Windows setup 스크립트 | OS 제공 |
| `PROCESSOR_ARCHITEW6432` | WOW64에서 실행 중일 때 실제 아키텍처. | OS 제공 · `devices/desktop/scripts/setup-bitwarden-cli.ps1` | OS 제공 |
| `WINDIR` | Windows 설치 디렉터리. | OS 제공 · 데스크톱 setup 스크립트 | OS 제공 |
| `SUDO_USER` | sudo 실행 시 원래 사용자 이름. 기본 저장소 경로·CUDA 경로의 사용자 홈을 정한다. | OS 제공 · `tools/repo-doctor/env_preflight.py`, `devices/jetson-nano-b01/scripts/setup_cuda_path.sh` | OS 제공 |
| `BASH_VERSION` | bash 버전 감지(스크립트 호환 분기). | OS 제공 · 셸 스크립트 | OS 제공 |
| `LC_ALL` | 로캘 강제 설정. | OS 제공 · 스크립트·테스트 | OS 제공 |
| `TERM` | 터미널 종류(이미지 프로토콜 자동 감지). | OS 제공 · `tools/silent-hub/term_image.py` | OS 제공 |
| `TERM_PROGRAM` | 터미널 프로그램 이름(iTerm2 등 감지). | OS 제공 · `tools/silent-hub/term_image.py` | OS 제공 |
| `COLORTERM` | 터미널 색상 지원 표시. | OS 제공 · 업스트림 TUI 스킬 스크립트 | OS 제공 |
| `TMUX` | tmux 안에서 실행 중인지 여부. | OS 제공 · 업스트림 TUI 스킬 테스트 | OS 제공 |
| `KITTY_WINDOW_ID` | kitty 터미널 창 식별자(이미지 프로토콜 감지). | OS 제공 · `tools/silent-hub/term_image.py` | OS 제공 |
| `GHOSTTY_RESOURCES_DIR` | Ghostty 터미널 리소스 경로(이미지 프로토콜 감지). | OS 제공 · `tools/silent-hub/term_image.py` | OS 제공 |
| `ITERM_SESSION_ID` | iTerm2 세션 식별자(이미지 프로토콜 감지). | OS 제공 · `tools/silent-hub/term_image.py` | OS 제공 |
| `WT_SESSION` | Windows Terminal 세션 식별자(이미지 프로토콜 감지). | OS 제공 · `tools/silent-hub/term_image.py` | OS 제공 |
| `UBUNTU_CODENAME` | Ubuntu 릴리스 코드명(/etc/os-release). | OS 제공 · 패키지 저장소 설정 스크립트 | OS 제공 |
| `VERSION_CODENAME` | Debian/Ubuntu 릴리스 코드명(/etc/os-release). | OS 제공 · 패키지 저장소 설정 스크립트 | OS 제공 |

## 6. CI/Automation

감시·자동 업데이트·헤드리스 API·Cloudflare Worker 바인딩처럼 자동화와 배포에 쓰는 키다. Cloudflare Worker 값은 `.env`가 아니라 `wrangler.toml`의 `[vars]` 또는 `wrangler secret put`으로 넣는다.

| 키 | 용도 | 범위·사용처 | 필수 | `.env.example` |
| --- | --- | --- | --- | --- |
| `CI` | CI 실행 여부. 로그 골든 테스트가 시간 의존 검사를 건너뛸 때 본다. | `tools/silent-log/test_log_golden.py` | 선택 | 아니오 |
| `SAFE_PULL_APPLY` | `1`이면 safe_pull_receiver가 실제로 pull한다(기본 dry-run). | `tools/silent-hub/safe_pull_receiver.py` | 선택 | 아니오 |
| `THRESHOLD` | Oracle 저사용량 경고 기준 CPU·메모리 사용률(%, 기본 20). | `devices/silent-oracle-1/scripts/setup-low-usage-alert.sh` | 선택 | 아니오 |
| `NODE_ENV` | Node.js 실행 모드(OmniRoute 기본 `production`). | `devices/ds218plus/projects/omniroute/.env.example` | 선택 | 예 |
| `PERSIST_TOKENS` | headless-duckapi에서 발급 토큰을 DATA_DIR에 영속 저장할지 여부. | `tools/headless-duckapi/server/api.js` | 선택 | 아니오 |
| `STRICT_MODELS` | headless-duckapi 모델 검증을 엄격히 할지 여부. | `tools/headless-duckapi/server/api.js` | 선택 | 아니오 |
| `RATE_LIMIT_RPM` | headless-duckapi 분당 요청 제한(기본 30). | `tools/headless-duckapi/server/api.js` | 선택 | 아니오 |
| `DUCKAI_NO_H2` | `1`이면 headless-duckapi가 HTTP/2를 끈다. | `tools/headless-duckapi/core/duckai.js` | 선택 | 아니오 |
| `DUCKAI_RETRY_429` | headless-duckapi가 429 응답을 재시도하는 설정. | `tools/headless-duckapi/core/duckai.js` | 선택 | 아니오 |
| `DB` | kakao-skill Cloudflare Worker의 D1 데이터베이스 바인딩 이름(비밀값 아님). | `devices/cloudflare-worker/projects/kakao-skill/wrangler.toml.example` | 선택 | 아니오 |
| `ALLOWED_TO` | email-push-webhook Worker의 수신 허용 주소 목록. | `devices/cloudflare-worker/projects/email-push-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `ALLOWED_FROM` | email-push-webhook Worker의 발신 허용 주소 목록. | `devices/cloudflare-worker/projects/email-push-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `FORWARD_TO` | email-push-webhook 웹훅 실패·미설정 시 대신 전달할 주소. | `devices/cloudflare-worker/projects/email-push-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `PREVIEW_MAX_CHARS` | email-push-webhook 미리보기 최대 글자 수(기본 500). | `devices/cloudflare-worker/projects/email-push-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `RAW_SCAN_MAX_BYTES` | email-push-webhook 원문 최대 스캔 바이트(기본 65536). | `devices/cloudflare-worker/projects/email-push-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `WEBHOOK_TIMEOUT_MS` | email-push-webhook 요청 시간 제한(ms, 기본 10000). | `devices/cloudflare-worker/projects/email-push-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `WEBHOOK_URL` | email-push/gmail-watch Worker가 전달할 로컬 웹훅 주소(`wrangler secret`). | `devices/cloudflare-worker/projects/email-push-webhook/worker.js`, `devices/cloudflare-worker/projects/gmail-watch-webhook/worker.js` | 선택 | 아니오 |
| `WEBHOOK_SECRET` | email-push·gmail-watch Worker의 웹훅 서명 검증 비밀값(`wrangler secret`). | `devices/cloudflare-worker/projects/email-push-webhook/worker.js`, `devices/cloudflare-worker/projects/gmail-watch-webhook/worker.js` | 선택 | 아니오 |
| `GITHUB_WEBHOOK_SECRET` | github-push-webhook Worker의 GitHub 웹훅 서명 비밀값. | `devices/cloudflare-worker/projects/github-push-webhook/worker.js`, `devices/cloudflare-worker/projects/github-push-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `LOCAL_UPDATE_URL` | github-push-webhook이 push 알림을 전달할 로컬 수신 주소. | `devices/cloudflare-worker/projects/github-push-webhook/worker.js`, `devices/cloudflare-worker/projects/github-push-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `LOCAL_UPDATE_TOKEN` | github-push-webhook·safe_pull_receiver가 공유하는 Bearer 토큰 및 HMAC 키. | `devices/cloudflare-worker/projects/github-push-webhook/worker.js`, `tools/silent-hub/safe_pull_receiver.py` | 선택 | 아니오 |
| `ALLOWED_REPO` | github-push-webhook이 전달할 저장소 제한(owner/name). | `devices/cloudflare-worker/projects/github-push-webhook/worker.js`, `devices/cloudflare-worker/projects/github-push-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `ALLOWED_REFS` | github-push-webhook이 전달할 ref 목록(기본 `refs/heads/main`). | `devices/cloudflare-worker/projects/github-push-webhook/worker.js`, `devices/cloudflare-worker/projects/github-push-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `FORWARD_TIMEOUT_MS` | github-push/gmail-watch Worker 전달 시간 제한(ms, 기본 5000). | `devices/cloudflare-worker/projects/github-push-webhook/wrangler.toml.example`, `devices/cloudflare-worker/projects/gmail-watch-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `ALLOWED_EMAIL` | gmail-watch-webhook이 전달할 메일함 제한. | `devices/cloudflare-worker/projects/gmail-watch-webhook/worker.js`, `devices/cloudflare-worker/projects/gmail-watch-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `GMAIL_WATCH_RENEW_URL` | Gmail watch 갱신 호출 주소. | `devices/cloudflare-worker/projects/gmail-watch-webhook/worker.js`, `devices/cloudflare-worker/projects/gmail-watch-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `GMAIL_WATCH_RENEW_TOKEN` | Gmail watch 갱신 호출 Bearer 토큰. | `devices/cloudflare-worker/projects/gmail-watch-webhook/worker.js`, `devices/cloudflare-worker/projects/gmail-watch-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `PUBSUB_PUSH_TOKEN` | gmail-watch-webhook Pub/Sub push 인증 토큰. | `devices/cloudflare-worker/projects/gmail-watch-webhook/worker.js`, `devices/cloudflare-worker/projects/gmail-watch-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `RENEW_TIMEOUT_MS` | Gmail watch 갱신 요청 시간 제한(ms, 기본 10000). | `devices/cloudflare-worker/projects/gmail-watch-webhook/wrangler.toml.example` | 선택 | 아니오 |
| `ORIGIN_URL` | silent-inbox-proxy Worker가 감쌀 NAS 원본 주소. | `devices/cloudflare-worker/projects/silent-inbox-proxy/wrangler.toml.example` | 선택 | 아니오 |

## 함께 보기

- [config/README.md](README.md) — 이 폴더의 설정 문서 목록
- [ports.md](ports.md) — 수신 포트 정본
- [bots.md](bots.md) — 봇·자동화 계정 정본
- [runners.md](runners.md) — 원샷 러너·진입점 정본
- [../docs/guides/setup-idempotency-contract.md](../docs/guides/setup-idempotency-contract.md) — 셋업 스크립트 멱등성 계약
