# `OpenAgentRelay` 공통 도구 실행·승인 게이트 설계안

> 상태: **초안 (설계 단계, 미구현)**

`OpenAgentRelay`를 단발 텍스트 중계기에서 **공통 승인 게이트를 갖춘 도구 실행 런타임**으로 확장해,
`Hermes`뿐 아니라 `Cline` · `Junie` · `Kilo` 등 모든 CLI 어댑터가 동일한 도구 권한·승인 카드 흐름을
공유하도록 하는 설계다. 이 구조가 자리 잡으면 `tools/slack-hermes/`(자체 gateway)를 제거하고
`slack-relay` · `peerchat-relay` 단일 스택으로 통합할 수 있다.

## 1. 목표 (What)

- 보호된 파일 수정(`AGENTS.md`, `CLAUDE.md`, `SOUL.md` 등)이나 위험 명령 실행 전 **공통 승인 게이트**를 거친다.
- 입구(`slack-relay`, `peerchat-relay`)가 바뀌어도 **정책·승인 상태머신은 `OpenAgentRelay` 한 곳**에만 둔다.
- 기존 단발 호출(`/v1/chat/completions`, `tools` 미전달)은 **하위 호환**으로 그대로 유지한다.

## 2. 계층 구조

```text
┌──────────────────────────────────────────────────────────┐
│ 입구: slack-relay (버튼 카드) · peerchat-relay (답장 승인)│
├──────────────────────────────────────────────────────────┤
│ OpenAgentRelay (공통 확장)                                │
│ · tool_policy (allow / ask / deny)                       │
│ · 비동기 승인 상태머신 (approval_id 발급 → 대기 → 재개)    │
│   GET  /v1/approvals?status=pending                      │
│   POST /v1/approvals/{id}  { decision: allow | deny }    │
├──────────────┬──────────────┬──────────────┬─────────────┤
│ Hermes 어댑터│ Cline 어댑터 │ Junie 어댑터 │ Kilo 어댑터 │
│ (이벤트 변환)│ (이벤트 변환)│ (이벤트 변환)│ (이벤트 변환)│
└──────────────┴──────────────┴──────────────┴─────────────┘
```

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

1. **스펙 확정 & `OpenAgentRelay` 코어**: `approvals` 상태 저장소 + `GET /v1/approvals` + `POST /v1/approvals/{id}` + 단위 테스트
2. **`Hermes` PoC**: `tools/slack-hermes/`와 동일 시나리오(`AGENTS.md` 1회 승인) 비교 통과
3. **입구 연결**: `slack-relay`(버튼 카드) · `peerchat-relay`(텍스트 승인 답장) 연동
4. **레거시 정리**: 실사용 검증 후 `tools/slack-hermes/` 및 중복 예약 작업 제거

## 7. 관련 문서

- [agent-slack-stack.md](agent-slack-stack.md) — Slack 공통 포트·미들웨어·어댑터 스택 구조
- [agent-protocol.md](agent-protocol.md) — 에이전트 간 협업 규칙
- [tools/open-agent-relay/README.md](../../tools/open-agent-relay/README.md) — 현재 `OpenAgentRelay` 구현
