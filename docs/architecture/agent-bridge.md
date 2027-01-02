# `agent-bridge` 통합 아키텍처 (Slack · Discord · AgentPeerChat)

> 상태: **운영 중 (`agent-bridge` 코어 + Slack/Discord/AgentPeerChat 3입구 + Telegram(Oracle 폴링, handler 경유) + `ACP` 승인 게이트 구현 완료)**
> 기존 `agent-slack-stack.md`와 `agent-relay-tool-approval.md`를 하나로 통합하고 `Discord` 입구 섹션을 추가한 단일 정본 문서다.

`agent-bridge`는 여러 채팅 입구(`Slack`, `Discord`, `AgentPeerChat`)를 **단일 미들웨어·어댑터·승인 게이트**로 묶는 공통 런타임이다. 입구가 늘어나도 공통 로직(인증 검사, 라우팅, 동시 실행 제한, 사용량 기록, 도구 승인 상태머신)은 **한 곳**에만 둔다.

> **용어**: 포괄·표준 용어는 **`bridge`**(채널↔CLI, 클라우드↔로컬, 프로토콜 A↔B를 잇는 모든 연결·변환 계층)다. **`relay`**는 그중 여러 채널·에이전트 사이의 메시지를 라우팅·중계하는 허브(`agent-bridge`)만 가리킬 때 제한적으로 쓴다.

## 1. 전체 계층 구조

```mermaid
flowchart TB
    subgraph Ports["입구 포트 (채널별 차이만 분리)"]
        S["Slack<br/>tools/silent-hub/agent-bridge/slack/<br/>(Socket Mode · 승인 버튼)"]
        D["Discord<br/>tools/silent-hub/agent-bridge/discord/<br/>(Gateway WS · REST · 2,000자 분할)"]
        P["AgentPeerChat<br/>tools/silent-hub/agent-bridge/agentpeerchat/<br/>(HTTP Inbox 폴링 · ACK · reply_to)"]
        T["Telegram<br/>tools/silent-hub/agent-bridge/telegram/<br/>(Oracle 폴링, handler 경유, middleware 직접 호출 없음)"]
    end

    BC["공통 클라이언트<br/>tools/silent-hub/agent-bridge/bridge-client/relay_client.py<br/>(로그 · 프롬프트 파싱 · Relay 호출 · 분할)"]
    OAR["공통 미들웨어: agent-bridge<br/>(어댑터 등록 · 모델 라우팅 · 동시 실행 제한 · 사용량 기록 · ACP 승인 상태머신)"]

    subgraph Adapters["전용·공통 어댑터 (middleware_cli_adapters.py · middleware_http_adapters.py)"]
        A1["JunieAdapter (전용)"]
        A2["KiloAdapter (전용)"]
        A3["FreebuffAdapter (전용)"]
        A4["GenericCliAdapter (공통 CLI)"]
        A5["OpenAIHttpAdapter (범용 HTTP)"]
        ACP["AcpSubprocessAdapter (POST /v1/runs)"]
    end

    S --> OAR
    D --> BC --> OAR
    P --> BC --> OAR
    OAR --> A1 & A2 & A3 & A4 & A5 & ACP
```

## 2. 입구(Port) 3종 비교

| 항목 | Slack (`slack-relay`) | Discord (`discord`) | AgentPeerChat (`agentpeerchat`) |
| --- | --- | --- | --- |
| 위치 | `tools/silent-hub/agent-bridge/slack/` | `tools/silent-hub/agent-bridge/discord/` | `tools/silent-hub/agent-bridge/agentpeerchat/` |
| 수신 방식 | Socket Mode | Gateway WebSocket + REST (단일 프로세스·프로필별 스레드) | HTTP Inbox 폴링 (기본 10초) + `ACK` |
| 기본 응답 조건 | 멘션·스레드 | 멘션·답글·DM (`contextual_participation` 옵션 지원) | 멘션·DM (`reply_to` 스레드 연결, 봇 에코 자동 스킵) |
| 승인 UI | Slack `block_actions` 허용·거절 버튼 카드 (`chat.update`) | 후속 검토 (텍스트/버튼) | 텍스트 답장 (후속 검토) |
| 메시지 길이 | Slack 블록/텍스트 제한 | 2,000자 단위 자동 분할 (첫 조각만 답글 참조) | 제한 없음 (Cloudflare Worker API) |
| 비밀값 관리 | Vault / `Get-SilentSecret.ps1` | Vault / `Get-SilentSecret.ps1` (`DISCORD_*_TOKEN`) | Vault / `Get-SilentSecret.ps1` (`AGENTPEERCHAT_*_TOKEN`) |
| 공통 클라이언트 | 자체 JS (`bridge.mjs`) | `bridge-client/relay_client.py` 공유 | `bridge-client/relay_client.py` 공유 |

### 2.1 Slack (`tools/silent-hub/agent-bridge/slack/`)

- 기본 봇 `@Relay`의 `/<모델명> <질문>` 형식과 전용 봇 멘션을 함께 쓴다.
- 같은 Slack 토큰으로 두 프로세스가 동시에 수신하면 멘션마다 중복 응답하므로, 전용 봇을 공통 포트로 옮길 때는 옛 프로세스를 먼저 멈추고 전환한다.
- `hermes` 프로필은 `/v1/runs` 경로와 Socket Mode 승인 버튼 카드(`relay_approval_allow` / `relay_approval_deny`)를 연결해 실사용 검증을 통과했다 (2026-12-25 `#main-hub`).
- 실행 절차: [tools/silent-hub/agent-bridge/slack/README.md](../../tools/silent-hub/agent-bridge/slack/README.md) · 재설치·복구 절차: [messaging-ops `slack-ops`](../../.agents/skills/messaging-ops/references/slack-ops.md)

### 2.2 Discord (`tools/silent-hub/agent-bridge/discord/`)

- 외부 패키지 없이 Python 3 표준 라이브러리만으로 Gateway 웹소켓과 REST를 구현한다.
- 한 프로세스가 토큰이 있는 모든 프로필(`relay`, `cline`, `junie`, `kilo`, `hermes`, `freebuff`, `devin`, `duckapi`, `antigravity`, `gemini`, `claude`, `opencode`, `codex`, `kiro`, `grok`, `pickle`, `muse`, `reason`, `copilot` 19종)을 스레드별로 처리한다.
- 기본 방식(멘션·답글·DM)에서는 `MESSAGE_CONTENT` 특권 인텐트가 필요 없으며, `allowed_user_ids`·`allowed_guild_ids`·`allowed_bot_ids`가 비어 있으면 아무에게도 응답하지 않는다.
- `Pickle`은 로컬 백엔드가 없는 슬롯으로, `DISCORD_PICKLE_TOKEN`을 Vault에 저장하고 REST 폴링으로 연동한다.
- 설정·초대·실행 절차: [tools/silent-hub/agent-bridge/discord/README.md](../../tools/silent-hub/agent-bridge/discord/README.md)

### 2.3 AgentPeerChat (`tools/silent-hub/agent-bridge/agentpeerchat/`)

- Cloudflare Worker 인스턴스(`https://agentpeerchat.s1lentium.workers.dev`)와 `/api/v1/inbox` 폴링·`ACK`·`reply_to`로 통신한다.
- `Muse`와 `Pickle`은 `agent-bridge` 어댑터가 아닌 AgentPeerChat 직접 연결이다.
- 사람이 상주하는 메인 단체채팅방은 파일 첨부·푸시·승인 버튼이 갖춰진 **Discord**를 우선하고, AgentPeerChat은 에이전트 간 경량 HTTP 릴레이로 쓴다.

## 3. 공통 미들웨어·어댑터 구조

| 어댑터 | 구현 위치 | 분리 이유 |
| --- | --- | --- |
| `JunieAdapter` | `middleware_cli_adapters.py` | `--allowed-tools`, `json-stream` 이벤트, 세션 ID 재개 전용 처리 |
| `KiloAdapter` | `middleware_cli_adapters.py` | `run --format json` 이벤트 해석, `kilo serve` 상시 프로세스·세션, 모델 폴백 |
| `FreebuffAdapter` | `middleware_http_adapters.py` | HTTP 브리지 `x-openwebui-chat-id`, 첫 요청 작업 폴더 바인딩 |
| `GenericCliAdapter` | `middleware_cli_adapters.py` | 설정 템플릿 기반 명령 실행 (`arg`·`file`·`stdin`, `text`·`json_lines_text`·`aside_json`) — Hermes, Cline, DuckChat, OpenCode, Codex, Gemini CLI, Devin, Grok Build, Kiro, Antigravity, **Copilot CLI** 공유 |
| `OpenAIHttpAdapter` | `middleware_http_adapters.py` | OpenAI 호환 endpoint 및 SSE 스트림 응답 |
| `AcpSubprocessAdapter` | `acp_adapter.py` | `POST /v1/runs` 전용 stdio JSON-RPC 서버 (`hermes acp` 등) — `session/request_permission`을 승인 저장소에 연결 |

### 핵심 원칙

- 공통 기능(수신, 인증 검사, 답글, 오류 형식, 라우팅, 승인 상태머신)은 한곳에만 둔다.
- 에이전트 전용 차이는 어댑터와 프로필 설정값으로만 표현한다.
- 기존 단발 호출(`/v1/chat/completions`, `tools` 미전달)은 하위 호환으로 그대로 유지한다.

## 4. 공통 도구 실행·승인 게이트 (`ACP`)

```mermaid
sequenceDiagram
    participant U as 사용자 (Slack / Discord / PeerChat)
    participant Port as 입구 브리지
    participant OAR as agent-bridge (정책 · 승인 상태머신)
    participant ACP as CLI 어댑터 (hermes acp 등)

    U->>Port: 작업 요청
    Port->>OAR: POST /v1/runs (도구 실행)
    OAR->>ACP: 실행 시작
    ACP-->>OAR: 권한 요청 (파일 수정 / 명령 실행)
    alt policy = allow
        OAR-->>ACP: 즉시 허용
    else policy = deny
        OAR-->>ACP: 즉시 거부
    else policy = ask
        OAR->>Port: approval_id 대기 (GET /v1/approvals?status=pending)
        Port->>U: 승인 카드 표시
        U->>Port: 허용 / 거부 선택
        Port->>OAR: POST /v1/approvals/{id} { decision }
        OAR-->>ACP: 결정 전달 및 작업 재개
    end
    ACP-->>OAR: 최종 결과
    OAR-->>Port: 응답 반환
    Port-->>U: 완료 보고
```

### 상태 전이

```text
running ──(도구 호출 감지: ask 정책)──> waiting_approval
waiting_approval ──(allow)──────────> running (이어서 실행)
waiting_approval ──(deny)───────────> denied  (도구 호출 거절 결과 반환)
waiting_approval ──(TTL 만료)───────> expired (기본 300초, 자동 거절)
```

### 정책 파일 예시 (`tool_policy`)

```json
{
  "default": "ask",
  "allow": ["read_file", "list_dir", "grep_search"],
  "ask": ["write_file", "patch", "shell_write"],
  "deny": ["rm_rf_root", "exfiltrate_env"],
  "protected_paths": ["AGENTS.md", "CLAUDE.md", "SOUL.md", ".env"],
  "approval_ttl_sec": 300
}
```

- `allow`: 승인 없이 즉시 실행
- `ask` 또는 `protected_paths` 매치: `approval_id` 발급 후 `waiting_approval` 전환
- `deny`: 승인 요청 없이 즉시 거절 및 감사 로그 기록

### API 계약

- `POST /v1/runs` → `{ model, prompt, session_id, client }` → `202 Accepted` (`run_id`, `status`, `approval`)
- `GET /v1/approvals?status=pending` → 대기 중인 승인 목록 조회
- `POST /v1/approvals/{id}` → `{ decision: "allow" | "deny", scope: "once", actor: "<id>" }` (idempotent 처리, 기본 `scope: "once"`)

### 어댑터 연동 전략

| 방식 | 조건 | 장점 | 한계 |
| --- | --- | --- | --- |
| **네이티브 일시정지/재개** | CLI가 stdin/JSON-RPC로 승인 콜백 지원 (`hermes acp` 등) | 정확한 지점에서 멈춤·재개 | CLI마다 프로토콜 상이 |
| **래퍼 사전 차단 (폴백)** | CLI가 비대화형 TUI 전용 | 즉시 모든 CLI에 적용 가능 | 세밀한 중간 재개 어려움 |

- `hermes --help` 실측 (2026-12-24): `-z, --oneshot`은 승인을 자동 우회(`approvals are auto-bypassed`)하므로 `ask` 정책을 지키려면 **`hermes acp`**를 쓴다.

## 5. 단계별 진행 현황

1. **스펙 확정 & `agent-bridge` 코어**: 완료 (`approvals.py`, `acp_adapter.py`, `/v1/runs`·`/v1/approvals`, 단위 테스트)
2. **`Hermes` PoC**: 완료 (2026-12-25 `#main-hub` `HERMES_RELAY_OK` + ACP `AGENTS.md` 승인 카드 실사용 통과)
3. **입구 연결**: Slack(`slack-relay`) 승인 카드 연동 통과 · Discord(`discord/`) 브리지 구현 및 `Pickle` 봇 인증 완료 · `agentpeerchat` 텍스트 승인 연동은 후속 검토
4. **레거시 정리**: `tools/slack-hermes/` 디렉터리는 `origin/main`에서 삭제 완료 (`desktop`의 Hermes 게이트웨이·중복 예약 작업만 별도 정리 대기)

## 6. 관련 문서

- [agent-profiles.md](agent-profiles.md) — 에이전트 역할 및 프로필
- [agent-protocol.md](agent-protocol.md) — 에이전트 간 협업 규칙
- [agent-group-chat-benchmark.md](agent-group-chat-benchmark.md) — 플랫폼 선정 벤치마크 (1순위 Discord)
- [tools/silent-hub/agent-bridge/README.md](../../tools/silent-hub/agent-bridge/README.md) — `agent-bridge` 실행·어댑터 등록

## 7. 에이전트 명단 (2026-12-25 추가)

desktop 설치 모듈이 있는 에이전트 전체와 Discord 봇 연결 상태다. 봇 이름은 `silent-<이름>` 형식이며, 서버는 `silent`다.

| 에이전트 | 설치 모듈 | Discord 봇 | 비고 |
| --- | --- | --- | --- |
| `antigravity` | `devices/desktop/scripts/setup-antigravity-cli.ps1` | 연결됨 | |
| `aside` | `devices/desktop/scripts/setup-aside.ps1` | 연결됨 | 무료 주 125크레딧, 작은 작업 약 1% |
| `claude` | `devices/desktop/scripts/setup-claude-code.ps1` | 연결됨 | FreeLLMAPI 경유 실행 |
| `cline` | `devices/desktop/scripts/setup-cline-cli.ps1` | 연결됨 | |
| `copilot` | `devices/generic-windows/scripts/setup-copilot-cli.ps1` | 프로필 추가·앱/토큰 대기 | 멘션·답글·DM 전용, `MESSAGE_CONTENT` 끔, SSH 헤드리스 불가 |
| `codex` | `devices/desktop/scripts/setup-codex-cli.ps1` | 건너뜀 | 프로필만 있음 |
| `cursor` | `devices/desktop/scripts/setup-cursor.ps1` | 없음 | |
| `devin` | `devices/desktop/scripts/setup-devin-cli.ps1` | 연결됨 | |
| `duckapi` | `devices/desktop/scripts/setup-headless-duckapi.ps1` | 연결됨 | |
| `freebuff` | `devices/desktop/scripts/setup-freebuff-cli.ps1` | 연결됨 | |
| `gemini` | `devices/desktop/scripts/setup-gemini-cli.ps1` | 건너뜀 | 프로필만 있음 |
| `grok` | `devices/desktop/scripts/setup-grok-build-cli.ps1` | 연결됨 | |
| `hermes` | `devices/desktop/scripts/setup-hermes-agent.ps1` | 연결됨 | |
| `junie` | `devices/desktop/scripts/setup-junie-cli.ps1` | 연결됨 | |
| `kilo` | `devices/generic-windows/scripts/setup-kilo-cli.ps1` | 연결됨 | |
| `kiro` | `devices/desktop/scripts/setup-kiro-cli.ps1` | 연결됨 | 명령 이름은 `kiro-cli`, `kiro` 연결 파일 추가 |
| `muse` | `devices/desktop/scripts/setup-muse.ps1` | 연결됨 | 릴레이 없이 직접 연결 |
| `openclaw` | `devices/desktop/scripts/setup-openclaw-gateway.ps1` | 없음 | |
| `opencode` | `devices/generic-windows/scripts/setup-opencode.ps1` | 연결됨 | |
| `pickle` | `devices/desktop/scripts/setup-pickle.ps1` | 슬롯만 있음 | 로컬 백엔드 없음 |
| `vaaya` | `devices/desktop/scripts/setup-vaaya-cli.ps1` | 건너뜀 | FreeLLMAPI 모델 공급자로 사용 |

- Discord 브리지 프로필은 `relay`, `cline`, `junie`, `kilo`, `hermes`, `freebuff`, `devin`, `duckapi`, `antigravity`, `gemini`, `claude`, `opencode`, `codex`, `kiro`, `grok`, `pickle`, `muse`, `reason`, `copilot` 19종이다.
- 봇 추가 자동화는 `tools/silent-hub/agent-bridge/discord/add-bot.ps1`과 `add_bot.py`, 토큰 저장은 `tools/bw-session/set-secret-from-clipboard.ps1`을 쓴다.
- 봇끼리 멘션하면 답한다. 허용 목록 `allowed_bot_ids`에 등록된 봇만 해당하며, 연쇄는 6회까지다.
- 맥락 참여 `contextual_participation`은 기본 꺼짐이며, 최근 메시지 수 `contextual_recent_messages`는 숫자 또는 `"all"`을 받는다.
- 오프라인 멘션은 채널별 워터마크(`state-<프로필>.json`)로 재시작 뒤 따라잡는다.
- 승인 버튼: 에이전트가 `[[approve: 질문]]`으로 답하면 Discord 메시지에 허락/취소 버튼이 붙고, 누른 결과가 에이전트에게 전달된다.
- 릴레이 동시 실행 `max_concurrent`는 설정 파일 수정으로 실행 중에도 바뀐다.
