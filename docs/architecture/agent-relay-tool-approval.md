# `OpenAgentRelay` 공통 도구 실행·승인 게이트 설계안

> 상태: **설계 확정, 백엔드 구현됨, 입구 연결 대기** (`approvals.py` 정책·승인 상태머신, `acp_adapter.py`, `/v1/runs`·`/v1/approvals` API와 단위 테스트까지 있음. `slack-relay` 버튼 카드와 스레드-세션 연결은 아직 없음)

`OpenAgentRelay`를 단발 텍스트 중계기에서 **공통 승인 게이트를 갖춘 도구 실행 런타임**으로 확장해,
`Hermes`뿐 아니라 `Cline` · `Junie` · `Kilo` 등 모든 CLI 어댑터가 동일한 도구 권한·승인 카드 흐름을
공유하도록 하는 설계다. 이 구조가 자리 잡으면 `slack-hermes/`(자체 gateway)를 제거하고
`slack-relay` · `agentpeerchat` 단일 스택으로 통합할 수 있다.

## 1. 목표 (What)

- 보호된 파일 수정(`AGENTS.md`, `CLAUDE.md`, `SOUL.md` 등)이나 위험 명령 실행 전 **공통 승인 게이트**를 거친다.
- 입구(`slack-relay`, `agentpeerchat`)가 바뀌어도 **정책·승인 상태머신은 `OpenAgentRelay` 한 곳**에만 둔다.
- 기존 단발 호출(`/v1/chat/completions`, `tools` 미전달)은 **하위 호환**으로 그대로 유지한다.

## 2. 계층 구조

```mermaid
sequenceDiagram
    participant U as 사용자 (Slack / Discord / PeerChat)
    participant Port as 입구 브리지 (slack-relay · agentpeerchat)
    participant OAR as OpenAgentRelay (정책 · 승인 상태머신)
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

```text
┌──────────────────────────────────────┐  ┌──────────────────────────────────────┐
│ 입구: slack-relay                    │  │ 입구: agentpeerchat                 │
│ tools/open-agent-relay/slack/bridge.mjs         │  │ tools/open-agent-relay/agentpeerchat/bridge.py       │
└──────────────────┬───────────────────┘  └───────────────────┬──────────────────┘
                   └──── POST /v1/chat/completions ────────────┘
                         (승인 API 호출은 현재 코드에서 확인되지 않음)
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ OpenAgentRelay (공통 API · 도구 정책 · 승인 상태)                            │
│ · tool_policy: allow / ask / deny                                           │
│ · 승인: approval_id 발급 → 대기 → 결정                                     │
│   GET  /v1/approvals?status=pending                                        │
│   POST /v1/approvals/{id}  { decision: allow | deny }                      │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
등록된 어댑터 종류 (tools/open-agent-relay/middleware.py main 2134~2140행)
┌───────────────────┬───────────────────┬─────────────────────┬─────────────────────┬─────────────────────┐
│ Junie Adapter     │ Kilo Adapter      │ FreeBuff Adapter    │ GenericCLIAdapter   │ OpenAIHttpAdapter   │
│ (이벤트 변환)      │ (이벤트 변환)      │ (이벤트 변환)        │ (이벤트 변환)        │ (이벤트 변환)        │
└───────────────────┴───────────────────┴─────────────────────┴─────────────────────┴─────────────────────┘
```

### 전용 어댑터별 분리 판정과 이력

- **Junie — 혼합:** `JunieAdapter`는 Junie 전용 `--allowed-tools`, `json-stream` 이벤트와 세션 ID를 처리한다. `GenericCliAdapter`는 설정된 명령을 실행해 텍스트 또는 JSON Lines 텍스트를 추출하지만 Junie 도구 제한이나 세션 재개를 구현하지 않는다(`middleware.py`의 `JunieAdapter._run()`, `_json_events()`, `_run_with_session()`과 `GenericCliAdapter.complete()`). 요구사항 문서는 2026-12-18에 Junie CLI의 `json-stream`·세션 옵션과 `Read`, `Glob`, `Grep` 허용 범위를 기록했다. Git에서 Junie 구현은 `1586aac`(2026-12-18, OpenAgentRelay 이동)에서 확인되고, 세션 캡처는 `c3b5da0`(2026-12-21)에서 추가됐다. 공통 CLI 어댑터는 `eed927e`(2026-12-23)에서 추가됐으므로 기존 구현의 이력이 앞서며, 현재도 Junie 전용 처리가 남아 있다.
- **Kilo — 혼합:** `KiloAdapter`는 `run --format json` 이벤트의 텍스트·오류 해석, `kilo serve`의 상시 프로세스와 세션, 모델 폴백을 처리한다. `GenericCliAdapter`에는 이 이벤트 구조나 상시 세션 관리가 없다(`middleware.py`의 `KiloAdapter._run()`, `_collect_events()`, `_serve_for()`와 `GenericCliAdapter.complete()`). Kilo 코드는 `1586aac`(2026-12-18, OpenAgentRelay 이동)에서 확인되며, `a82c388`(2026-12-20)은 Kilo serve와 Freebuff 백엔드를 추가했다. 이는 `eed927e`(2026-12-23)의 공통 CLI 어댑터보다 앞선 구현이고, 현재 구현도 Kilo 전용 세션·이벤트 처리를 요구한다.
- **Freebuff — 혼합:** Freebuff는 로컬 CLI 명령이 아니라 OpenAI 호환 브리지를 호출한다. `FreebuffAdapter`는 채팅별 `x-openwebui-chat-id`, 첫 요청의 `freebuff-new` 작업 폴더 바인딩, 브리지 세션 재사용을 처리하는 반면 `GenericCliAdapter`는 로컬 명령을 실행한다. 일반 HTTP 어댑터와도 채팅 ID·폴더 바인딩 방식이 다르다(`middleware.py`의 `FreebuffAdapter._post()`, `_bind()`, `_open_chat()` 및 `OpenAIHttpAdapter._post()`). 요구사항 문서는 2026-12-18에 Freebuff CLI가 비대화형 모드 없이 TUI만 제공한다고 기록했고, `a82c388`(2026-12-20)에서 Freebuff 백엔드를 추가했다. 공통 CLI 어댑터 추가 커밋 `eed927e`(2026-12-23)보다 먼저 생겼으며, 현재 구현도 브리지 전용 세션·바인딩 처리를 한다.

GenericCLIAdapter 경로의 예제 에이전트: Hermes, Cline, Claude, DuckChat, OpenCode, Codex, Gemini CLI, Devin, Grok Build, Kiro, Antigravity (`tools/open-agent-relay/config.example.json`에서 `adapter: cli`). 코드의 구현 클래스명은 `GenericCliAdapter`와 `FreebuffAdapter`다. `claude` 경로는 설정에 있지만 기존 13개 에이전트 표에는 없으므로 표는 그대로 둔다. `OpenAIHttpAdapter`는 `main()`의 adapters 등록 딕셔너리에 포함되어 있어 같은 layer에 넣었다. 다만 기존 13개 에이전트 예제 중 `openai_http`를 지정한 모델 경로는 없다.

별도 실행 경로:
```text
  POST /v1/runs → AcpSubprocessAdapter (acp_adapter.py)
  ACP JSON-RPC: initialize → session/new → session/prompt / session/request_permission
  (5개 채팅 어댑터 등록과는 별도. Hermes 예제 모델은 현재 adapter: cli로 설정됨.)

Muse · Pickle ── AgentPeerChat 직접 연결 (사용자 확정 · 저장소 외부)
               └─ OpenAgentRelay 어댑터가 아님
```

기존 설계의 승인 UX 목표(Slack 버튼 · AgentPeerChat 답장)는 유지한다. 다만 `slack-relay`와 `agentpeerchat`가 현재 호출하는 경로는 `/v1/chat/completions`이며, 승인 API를 호출하는 코드는 확인되지 않았다. Muse와 Pickle은 사용자 확정에 따라 Relay 어댑터가 아닌 AgentPeerChat 직접 연결로 표시했으며, 해당 외부 연결 자체는 이 저장소에서 검증하지 않았다.

### 에이전트별 상태 (예제 설정 기준)

| 에이전트 | 상태 | OpenAgentRelay 모델 / 어댑터 예제 | AgentPeerChat 프로필 예제 |
| --- | --- | --- | --- |
| Hermes | 구현됨 | `hermes` / `cli` — `tools/open-agent-relay/config.example.json` 48~59행 | `hermes` — `tools/open-agent-relay/agentpeerchat/config.example.json` 27~30행 |
| Cline | 구현됨 | `cline` / `cli` — `tools/open-agent-relay/config.example.json` 31~47행 | `cline` — `tools/open-agent-relay/agentpeerchat/config.example.json` 12~15행 |
| Junie | 구현됨 | `junie` / `junie` — `tools/open-agent-relay/config.example.json` 9~18행 | `junie` — `tools/open-agent-relay/agentpeerchat/config.example.json` 17~20행 |
| Kilo | 구현됨 | `kilo` / `kilo` — `tools/open-agent-relay/config.example.json` 19~24행 | `kilo` — `tools/open-agent-relay/agentpeerchat/config.example.json` 22~25행 |
| Freebuff | 구현됨 | `freebuff` / `freebuff` — `tools/open-agent-relay/config.example.json` 25~30행 | `freebuff` — `tools/open-agent-relay/agentpeerchat/config.example.json` 32~35행 |
| DuckChat | 구현됨 | `duckchat` / `cli` — `tools/open-agent-relay/config.example.json` 75~86행 | `duckchat` — `tools/open-agent-relay/agentpeerchat/config.example.json` 42~45행 |
| OpenCode | 구현됨 | `opencode` / `cli` — `tools/open-agent-relay/config.example.json` 124~134행 | `opencode` — `tools/open-agent-relay/agentpeerchat/config.example.json` 62~65행 |
| Codex | 구현됨 | `codex` / `cli` — `tools/open-agent-relay/config.example.json` 136~146행 | `codex` — `tools/open-agent-relay/agentpeerchat/config.example.json` 67~70행 |
| Gemini CLI | 구현됨 | `gemini` / `cli` — `tools/open-agent-relay/config.example.json` 100~110행 | `gemini` — `tools/open-agent-relay/agentpeerchat/config.example.json` 52~55행 |
| Devin | 구현됨 | `devin` / `cli` — `tools/open-agent-relay/config.example.json` 60~73행 | `devin` — `tools/open-agent-relay/agentpeerchat/config.example.json` 37~40행 |
| Grok Build | 구현됨 | `grok` / `cli` — `tools/open-agent-relay/config.example.json` 161~171행 | `grok` — `tools/open-agent-relay/agentpeerchat/config.example.json` 77~80행 |
| Kiro | 구현됨 | `kiro` / `cli` — `tools/open-agent-relay/config.example.json` 148~159행 | `kiro` — `tools/open-agent-relay/agentpeerchat/config.example.json` 72~75행 |
| Antigravity | 구현됨 | `antigravity` / `cli` — `tools/open-agent-relay/config.example.json` 88~99행 | `antigravity` — `tools/open-agent-relay/agentpeerchat/config.example.json` 47~50행 |

`구현됨`은 두 예제 설정에 모델 경로와 AgentPeerChat 프로필이 모두 있다는 뜻이다. 모델 경로는 `enabled: false`가 기본값이며, 실제 `config.json`의 활성 상태는 확인하지 않았다. “프로필만 추가하면 됨”이나 “어댑터 구현 필요”로 판정된 항목은 없다. 어댑터 등록은 `tools/open-agent-relay/middleware.py` 2134~2140행을 기준으로 했다.

### 어댑터별 구현과 분리 이유

- **전용 모델 어댑터:** Junie는 허용 도구 목록과 JSON 스트림·세션 ID를 처리하고(`tools/open-agent-relay/middleware.py` 604~621행, 690~713행), Kilo는 CLI JSON 이벤트와 상시 `serve` 세션을 처리한다(같은 파일 782~826행, 828~886행, 889~930행). 각각의 CLI 출력·세션 규칙이 달라 전용 구현을 둔다.
- **전용 모델 어댑터:** Freebuff는 OpenAI 호환 HTTP endpoint를 쓰지만 채팅별 `x-openwebui-chat-id`와 작업 폴더 바인딩을 처리한다(`tools/open-agent-relay/middleware.py` 1198~1207행, 1215~1238행). 이 세션·바인딩 동작이 일반 HTTP 어댑터와 달라 별도 구현이다.
- **공통 어댑터:** `GenericCliAdapter`는 설정된 명령 템플릿을 실행하며 입력 전달 방식(`arg`·`file`·`stdin`)과 출력 파싱(`text`·`json_lines_text`)을 공통 처리한다(`tools/open-agent-relay/middleware.py` 1559~1629행). Hermes와 Cline도 각각 텍스트 및 JSON Lines 출력을 설정해 이 공통 경로를 쓰며(`tools/open-agent-relay/config.example.json` 31~59행), DuckChat, OpenCode, Codex, Gemini CLI, Devin, Grok Build, Kiro, Antigravity도 이를 공유한다.
- **범용 HTTP 어댑터:** `OpenAIHttpAdapter`는 OpenAI 호환 endpoint에 요청하고 SSE 응답을 읽는다(`tools/open-agent-relay/middleware.py` 1397~1479행). 등록된 어댑터지만 위 13개 에이전트 예제 중 이 어댑터를 지정한 모델 경로는 없다.
- **별도 Hermes ACP 경로:** `/v1/runs`가 `AcpSubprocessAdapter`를 만들고, JSON-RPC 세션 및 `session/request_permission` 요청을 승인 저장소에 연결한다(`tools/open-agent-relay/middleware.py` 1879~1905행, `tools/open-agent-relay/acp_adapter.py` 27~69행, 108~128행, 131~177행). 이는 `main`의 5개 채팅 어댑터 등록과 별개이며, Hermes 예제 모델은 `cli` 경로다. 현재 설정이 자동으로 `hermes acp`를 선택한다고 볼 근거는 없다.
- **입구 브리지:** `slack-relay`는 Slack 대화와 OpenAgentRelay 호출을, `agentpeerchat`은 AgentPeerChat inbox·답장·ACK와 OpenAgentRelay 호출을 잇는다(`tools/open-agent-relay/slack/bridge.mjs` 689~704행, 844~860행; `tools/open-agent-relay/agentpeerchat/bridge.py` 117~146행, 166~209행). 둘은 에이전트 실행 어댑터와 구분한다.
- **DuckChat:** 별도 브리지는 확인되지 않았다. 예제 설정에서 `duckchat --prompt - --json` 명령과 `stdin` 전달을 쓰는 공통 `cli` 경로다(`tools/open-agent-relay/config.example.json` 75~86행).

## 3. 공통 승인 상태머신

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

## 4. API 계약 (초안)

### 4-1. 작업 시작 (`POST /v1/runs`)

```json
{
  "model": "hermes",
  "prompt": "AGENTS.md 오타 하나만 고쳐줘",
  "session_id": "sess_optional_01",
  "client": "slack-relay"
}
```

응답 (`202 Accepted` 또는 즉시 완료 시 `200 OK`):

```json
{
  "run_id": "run_01abc",
  "status": "waiting_approval",
  "approval": {
    "id": "apr_01xyz",
    "tool": "patch",
    "target": "AGENTS.md",
    "summary": "AGENTS.md 12줄 오타 수정",
    "expires_at": "2026-12-24T00:05:00Z"
  }
}
```

### 4-2. 승인·거절 (`POST /v1/approvals/{id}`)

```json
{
  "decision": "allow",
  "scope": "once",
  "actor": "silent"
}
```

- `scope`: `"once"` 기본 (1회 허용만 기본값으로 두어 과도한 권한 확장을 막는다)
- 동일 `approval_id` 재호출은 **idempotent** 하게 처리한다(이미 처리된 경우 `409` 또는 현재 상태 반환).
- `decision` 이후 `run_id`는 같은 `session_id`로 실행을 재개하고 최종 결과를 반환한다.

## 5. 어댑터 연동 전략 (2가지)

| 방식 | 조건 | 장점 | 한계 |
| --- | --- | --- | --- |
| **네이티브 일시정지/재개** | CLI가 stdin/JSON-RPC로 승인 콜백 지원 | 정확한 지점에서 멈춤·재개 | CLI마다 프로토콜 상이 |
| **래퍼 사전 차단 (폴백)** | CLI가 비대화형 TUI 전용 | 즉시 모든 CLI에 적용 가능 | 세밀한 중간 재개 어려움 |

- 1차 검증 대상: **`Hermes`** (현재 `gateway`가 이미 `security.protected_instruction_files` 승인 흐름을 보유하므로 동작 비교 기준이 명확함)
  - **`hermes --help` 실측 확인 (2026-12-24)**:
    - `-z, --oneshot`: 도구·메모리·`AGENTS.md`는 로드되지만 **승인이 자동 우회(`approvals are auto-bypassed`)**된다. 따라서 `ask` 정책을 지키려면 `-z` 대신 아래 네이티브 프로토콜을 써야 한다.
    - **`hermes acp`**: **ACP(Agent Client Protocol) 서버**로 stdio JSON-RPC 양방향 통신을 네이티브 지원한다 → **1순위 어댑터 경로** (세션 유지 + 도구 승인 일시정지/재개).
    - 보조 옵션: `hermes serve`(헤드리스 백엔드), `--usage-file PATH`(실패 시에도 JSON 토큰/비용 리포트 기록), `-t TOOLSETS`, `--checkpoints`, `--resume SESSION`.
- 2차 확장: `Cline` · `Junie` · `Kilo` 어댑터 순차 편입

## 6. 단계별 적용 계획

1. **스펙 확정 & `OpenAgentRelay` 코어**: 완료. `approvals` 상태 저장소 + `GET /v1/approvals` + `POST /v1/approvals/{id}` + 단위 테스트
2. **`Hermes` PoC**: 대기. `hermes acp` 경로로 `slack-hermes/`와 동일 시나리오(`AGENTS.md` 1회 승인) 비교 통과
3. **입구 연결**: 대기. `slack-relay`는 Slack 스레드 하나에 ACP 세션 하나를 묶어 상주 세션 맥락을 유지하고, 승인 요청 시 허용·거절 버튼 카드를 올려 클릭을 `POST /v1/approvals/{id}`로 보낸다. `agentpeerchat`은 텍스트 승인 답장으로 연동한다. ACP가 없는 에이전트는 세션 이어받기를 공통으로 쓰고 승인은 실행 전 차단으로 붙인다.
4. **레거시 정리**: 실사용 검증 후 `slack-hermes/`, Hermes 게이트웨이, 중복 예약 작업 제거. 그전까지 게이트웨이는 유지한다.

## 7. 관련 문서

- [agent-slack-stack.md](agent-slack-stack.md) — Slack 공통 포트·미들웨어·어댑터 스택 구조
- [agent-protocol.md](agent-protocol.md) — 에이전트 간 협업 규칙
- [tools/open-agent-relay/README.md](../../tools/open-agent-relay/README.md) — 현재 `OpenAgentRelay` 구현

## 8. 작업 지시 (이 문서만으로 착수 가능하게)

이 절은 Hermes 파일럿을 다른 에이전트가 이 문서만 읽고 진행할 수 있게 적은 실행 지시다. 설계 판단이 필요한 지점은 기본값을 정해 두었으므로, 바꾸려면 착수 전에 보고하고 승인받는다.

### 8.1 범위와 대상 파일

- `tools/open-agent-relay/middleware.py`: `/v1/runs`가 모델 설정의 `acp_command`를 우선 쓰게 한다. 없으면 기존 `command`를 쓴다.
- `tools/open-agent-relay/acp_adapter.py`: 세션 이어받기를 추가한다(8.3).
- `tools/open-agent-relay/config.example.json`: `hermes` 모델에 `acp_command` 예시를 넣는다. 실제 `config.json`은 desktop에서만 고치고, 토큰 값은 출력·기록하지 않으며, 고치기 전 백업 파일을 만든다.
- `tools/open-agent-relay/slack/bridge.mjs`: hermes 프로필만 `/v1/runs` 경로를 쓰고, 승인 버튼 카드와 클릭 처리를 추가한다(8.4). 다른 프로필의 `/v1/chat/completions` 경로는 바꾸지 않는다.
- `tools/open-agent-relay/slack/bridge.test.mjs`, `tools/open-agent-relay/tests/test_approvals.py`: 새 동작의 단위 테스트를 추가한다.
- `tools/open-agent-relay/slack/run-hermes-bridge.ps1`: `run-cline-bridge.ps1`과 같은 형식으로 만든다. 로그는 `tmp/slack-relay-hermes.log`.
- `tools/open-agent-relay/slack/README.md`, `tools/background-tray/tray-config.json`: hermes 프로필 실행 방법과 `hermes@slack-relay` 감시 항목을 등록한다.
- 범위 밖: `slack-hermes/` 삭제, Hermes 게이트웨이 중지·삭제, 다른 에이전트 전환. 파일럿 검증 통과 뒤 별도 승인으로 진행한다.

### 8.2 Hermes 설정 형식

```json
"hermes": {
  "adapter": "cli",
  "command": ["<hermes.exe 경로>", "-z", "{prompt}"],
  "acp_command": ["<hermes.exe 경로>", "acp"]
}
```

- `command`는 기존 일회성 경로용으로 남긴다. `-z`는 승인을 자동 우회하므로 승인 경로에서는 쓰지 않는다.
- 경로는 기존 `command`에 적힌 실행 파일 경로를 그대로 재사용한다. 새 경로를 추측하지 않는다.

### 8.3 세션 이어받기

- 먼저 `hermes acp`의 `initialize` 응답에서 세션 불러오기(`session/load`) 지원 여부를 확인해 문서에 기록한다.
- 지원하면 `AcpClientSession.prompt()`가 `session_id`를 받아 `session/load`를 먼저 시도하고, 실패하면 `session/new`로 새 세션을 만든다.
- 지원하지 않으면 새 세션을 만들고, Slack 스레드 최근 글 20개를 프롬프트 앞에 붙이는 기존 방식으로 맥락을 잇는다. 이 경우 상주 세션 맥락은 부분 달성으로 보고한다.
- 스레드와 세션의 연결은 `tmp/slack-relay-sessions.json`에 저장한다. 키는 `{프로필}:{채널 ID}:{스레드 ts}`, 값은 `{session_id, updated_at}`이다. 7일 지난 항목은 지운다. 파일은 임시 파일에 쓴 뒤 교체하는 방식으로 원자적으로 갱신한다. `tmp/`는 git에 넣지 않는다.

### 8.4 Slack 승인 버튼

- hermes 프로필이 멘션을 받으면 `POST /v1/runs`로 실행을 시작하고, 2초 간격으로 `GET /v1/runs/{run_id}`를 확인한다. 인증은 기존 `OPEN_AGENT_RELAY_TOKEN`을 쓴다.
- 실행 중 승인 대기가 생기면 같은 스레드에 버튼 카드를 한 번만 올린다. 카드에는 도구 이름, 대상, 요약, 만료 시각을 적는다. 버튼은 허용(`action_id: relay_approval_allow`)과 거절(`action_id: relay_approval_deny`) 두 개이며, 버튼 값은 `approval_id`다.
- 클릭은 Socket Mode 상호작용 이벤트(`block_actions`)로 받는다. 봉투(envelope) 확인 응답을 먼저 보내고, 기존 허용 사용자 목록에 있는 사람만 결정할 수 있다. 목록 밖 클릭은 무시하고 로그에만 남긴다.
- 결정은 `POST /v1/approvals/{approval_id}`에 `{decision: allow|deny, scope: once, actor: 클릭한 사용자 ID}`로 보낸다.
- 결정 뒤 카드를 `chat.update`로 바꿔 결정 결과와 결정한 사람을 표시한다. 만료(기본 300초)되면 만료로 표시한다. 이미 결정된 승인의 재클릭은 현재 상태를 표시하고 다시 보내지 않는다.
- Slack 앱 상호작용 설정이 꺼져 있으면 버튼 클릭이 오지 않는다. 착수 시 실제 클릭 한 번으로 먼저 확인하고, 안 오면 그 사실을 보고한 뒤 멈춘다. 앱 설정을 임의로 바꾸지 않는다.

### 8.5 검증

1. 단위 테스트: `node --test tools/open-agent-relay/slack/bridge.test.mjs`와 `python -m pytest tools/open-agent-relay/tests/test_approvals.py`가 통과해야 한다.
2. 실제 시험 전 착수 보고를 한다. 시험 전송임을 명시하고, 대상 채널과 내용을 먼저 알린다.
3. 게이트웨이와 같은 봇 토큰을 동시에 쓰면 답이 갈라지므로, 실제 시험 동안만 게이트웨이를 멈추고 hermes 프로필을 띄운다. 시험이 끝나면 원래 상태로 되돌린다.
4. 통과 기준: `@Hermes_Bot` 멘션에 스레드 답장이 오고, 보호 파일(`AGENTS.md`) 수정 요청에서 승인 카드가 뜨며, 허용하면 수정이 진행되고 거절하면 진행되지 않으며, 같은 스레드 후속 질문에서 앞 맥락을 이어받는다.
5. 실패하면 게이트웨이를 원래대로 띄우고, 막힌 지점과 로그 위치를 보고한다. 파일럿 실패를 이유로 게이트웨이를 지우지 않는다.

### 8.6 금지 사항

- 검증 통과와 별도 승인 전에는 `slack-hermes/`, Hermes 게이트웨이, 예약 작업 `Slack Hermes`·`Slack Hermes Compact`를 지우거나 끈 채로 두지 않는다.
- 토큰·비밀값을 채팅, Slack, 로그, 커밋에 적지 않는다. 설정 파일에서 읽은 값은 출력하지 않는다.
- desktop에서 창을 띄우거나 키보드 포커스를 뺏지 않는다. 예약 작업은 기존 브리지와 같은 headless 방식으로 등록한다.
- 커밋은 지시받았을 때만 하고, 이 작업 파일만 넣는다. 푸시 뒤 CI 결과를 확인하고 보고한다.
