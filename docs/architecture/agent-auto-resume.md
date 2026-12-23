# 에이전트 자동 작업 재개(Auto-Resume) 알고리즘

- **기준일**: 2026-12-23 (KST)
- **관련 문서**: [agent-free-quota-resets.md](agent-free-quota-resets.md) · [agent-scheduler.md](agent-scheduler.md) · [pickle-constraints.md](pickle-constraints.md)
- **목적**: 에이전트가 무료 사용량 한도·용량 포화·일시 오류로 멈춘 뒤, **사람이 다시 깨우지 않아도** 리셋 시점 이후에 안전하게 작업을 이어서 끝내는 공용 패턴을 정의한다.

---

## 1. 핵심 원칙 (3줄)

1. **자동 복귀 트리거를 보장한다**: 자체 자동 재개가 있는 에이전트는 그대로 활용하고, **자체 재개가 없는 에이전트**는 내장 스케줄러 또는 외부 웨이크업 주체(Windows 작업 스케줄러/크론)로 `resume_after` 이후에 깨운다.
2. **작업 상태(체크포인트)는 대화 밖 파일/큐에 남긴다**: 오류가 채팅에 안 찍히는 에이전트(`Pickle` 등)도 다음 실행에서 중단 지점을 정확히 찾을 수 있어야 한다.
3. **무한 재시도·중복 실행을 구조적으로 막는다**: `task_id`·`resume_after`·`attempt`·`lock`이 없으면 429 폭탄이나 이중 커밋이 난다.

---

## 2. 전체 흐름

```mermaid
flowchart TD
    A[작업 실행] --> B{완료?}
    B -- 예 --> C[상태 = done<br/>잠금 해제]
    B -- 아니오 --> D{중단 원인 분류}
    D -- 한도 소진 429 / Quota --> E[리셋 시각 계산<br/>resume_after 설정]
    D -- 용량 포화 / 5xx --> F[지수 백오프<br/>+ OpenAgentRelay fallback 검토]
    D -- 입력·승인 필요 --> G[상태 = blocked_human<br/>자동 재시도 중지 + 알림 1회]
    E --> H[체크포인트 저장<br/>상태 = waiting_reset]
    F --> H
    H --> I[외부 스케줄러가<br/>resume_after 이후 호출]
    I --> J{잠금 획득 &<br/>max_attempts 미만?}
    J -- 예 --> K[최소 프로브 1회]
    K -- 성공 --> A
    K -- 아직 429 --> E
    J -- 아니오 --> G
```

---

## 3. 공용 상태 스키마 (작업 큐 1건 기준)

```json
{
  "task_id": "2026-12-23-m11-build",
  "agent": "cline",
  "status": "waiting_reset",
  "checkpoint": {
    "repo": "silent_sdk",
    "branch": "chore/m11",
    "last_commit": "82f7208",
    "next_step": "go test ./... 실행 후 실패 항목 보고",
    "source_thread": "C0CUL4SRDUH:1797956791.952439"
  },
  "quota_reason": "429 INFERENCE_CAP_ERROR: Try again in 21h 21m",
  "resume_after": "2026-12-24T01:25:00+09:00",
  "attempt": 1,
  "max_attempts": 3,
  "lock_owner": null,
  "updated_at": "2026-12-23T04:05:00+09:00"
}
```

| `status` 값 | 의미 | 스케줄러 동작 |
| --- | --- | --- |
| `pending` | 아직 미실행 | 즉시 실행 대상 |
| `running` | 현재 실행 중 (`lock_owner` 보유) | 중복 호출 금지 (TTL 만료 시 회수) |
| `waiting_reset` | 한도/오류로 대기 중 | `now >= resume_after`일 때만 프로브 후 재개 |
| `blocked_human` | 승인·토큰·선택 필요 | 자동 재시도 **절대 금지**, 알림 1회만 |
| `done` | 검증까지 완료 | 종료 |

---

## 4. 에이전트별 `resume_after` 계산 규칙

[agent-free-quota-resets.md](agent-free-quota-resets.md)의 리셋 유형에 따라 4가지로 나눈다.

| 유형 | 해당 에이전트 | `resume_after` 계산 | 비고 / 웨이크업 주체 |
| --- | --- | --- | --- |
| **A. 고정 시각형** | `Pickle` (`04:00 KST`), `DuckChat` (`09:00 KST`), `Gemini API` (`17:00`/`16:00 KST`), `Kilo` (매시 정각 UTC) | 다음 리셋 시각 **+ 5분** (예: `Pickle`은 매일 `04:05 KST`) | `Pickle`: 내장 `scheduled-actions/`<br/>기타: Windows 작업 스케줄러 / `Muse_Bot` |
| **B. 카운트다운/계정 시계형** | `Cline`, `Antigravity` (`agy`), `OpenCode` | 에러/조회값 그대로 파싱:<br/>- `Cline`: `Try again in Xh Ym` + 2분<br/>- `Antigravity`: `agy -p "/usage" --output-format json`의 `reset_time` + 2분<br/>- `OpenCode`: `Resets at ...` + 5분 | 파싱 실패 시 기본 `1시간` 백오프 후 최소 프로브 |
| **C. 용량 포화 / 무카운트다운형** | `Junie Lite`, `Devin Free` | **짧은 지수 백오프** (`5m → 15m → 45m → 2h`, 상한 `2h`) | `Junie Lite`는 멈추면 폴백이 없으므로 `OpenAgentRelay`의 `fallback_models`로 다른 모델에 위임 가능 |
| **D. 장기(월간) 소진형** | `Kiro` (매월 1일) | 다음 달 1일 `09:00 KST` — 대기 시간이 길면 자동 대기 대신 **대체 에이전트 이관** | `max_attempts`와 무관하게 즉시 폴백 권장 |

> **최소 프로브 원칙**: 리셋 시각이 지난 뒤 본 작업을 바로 붓기 전에, `Reply only OK.` 수준의 1회 호출(또는 `agy -p "/usage"`)로 실제 복구 여부를 먼저 확인한다. 특히 `Kilo`처럼 `Retry-After`를 안 주는 게이트웨이는 이 프로브가 사실상 유일한 확인 수단이다.

---

## 5. 안전장치 (중복·폭주 방지)

1. **원자적 잠금(Single-flight)**: 같은 `task_id`·같은 `thread_ts`는 동시에 1개 프로세스만 실행한다.
2. **시도 상한(`max_attempts = 3`)**: 같은 원인으로 3회 연속 실패하면 `blocked_human`으로 바꾸고 `silent`님(또는 `#pair-muse-pickle`)에 1회만 보고한다.
3. **고위험 작업 재실행 금지**: 결제·삭제·외부 발송·권한 변경은 중단 후 상태가 불명확하면 **자동 재실행하지 않고** `blocked_human`으로 멈춘다.
4. **중단 원인 구분**: `429`(한도 소진)와 `인증 오류(401/403)`·`모델 미존재(404)`를 섞지 않는다. `401/403/404`는 리셋을 기다려도 안 풀리므로 즉시 `blocked_human` 처리한다.
5. **대체 에이전트 폴백 기준**: 본 작업의 `next_step`이 **stateless(단발 분석·문서·검토)**면 `OpenAgentRelay` `fallback_models`로 즉시 넘기고, 로컬 권한·고유 계정이 필요한 작업만 원래 에이전트 리셋을 기다린다.

---

## 6. 단계별 적용 로드맵 (제안)

1. **1단계 (`Pickle` — 완료)**: 매일 `04:05 KST` `🔄 04시 리셋 후 미완료 작업 재개` 등록 (마지막 대화·미답변 지시·슬랙 `pending` 점검).
2. **2단계 (`OpenAgentRelay`)**: `429` 에러 본문 파싱(`Cline`의 `Try again in ...`, `Retry-After` 헤더) + 작업별 대기 큐(`waiting_reset`) 추가.
3. **3단계 (`desktop` 통합 워커)**: `Muse_Bot` 또는 Windows 작업 스케줄러가 매 10~15분마다 큐 파일의 `waiting_reset` 항목 중 `now >= resume_after`만 골라 프로브 → 재개.

> **에이전트별 연동 특이사항 (`Pickle` 포함)**
> - **`Pickle`**은 격리 컨테이너 환경이라 `desktop` 로컬 큐 파일을 직접 읽을 수 없다([pickle-constraints.md](pickle-constraints.md)). 2·3단계 통합 큐에 연동하려면 큐 상태를 **GitHub 또는 Slack**으로 공유해야 하며, 자체 중단 감지는 오류가 채팅에 안 남으므로 "오류 문자열"이 아닌 **마지막 대화 흐름·미답변 지시·`pending` 상태**를 기준으로 판단한다.
