# Agent Rendezvous & Handshake Protocol

> **에이전트 랑데부·핸드셰이크 프로토콜 (`agent-*` 공통 설계안)**
> 서로 다른 VM/컨테이너에 격리된 두 에이전트(`Pickle` ↔ `Muse`)가 **이메일 Wake-Up 트리거**로 깨어나 실시간 연결 통로를 열고 작업을 시작하는 두 가지 랑데부 시나리오(Direct / NAS Relay)를 정의한다.

## 핵심 용어

| 용어 | 의미 |
| --- | --- |
| **Wake-Up Signal** | 상대를 즉시 깨우는 경량 신호 (예: `silentium@muse.ai` 이메일 트리거, 본문 비밀값 0) |
| **Rendezvous Point** | 두 에이전트가 만나는 합의 지점 (Plan A: 상대 직결, Plan B: 상시 가동 `silent-nas`) |
| **Handshake** | 연결 요청 → 상대 수락/오픈 → 채널 확인(`ACK`) → 작업 시작의 3~4단계 절차 |

## 현재 환경 기준 실행 가능성

| 시나리오 | 네트워크 전제 | 현재 가능 여부 (사실 기준) |
| --- | --- | --- |
| **Plan A (Direct P2P)** | 양쪽 VM 모두 인바운드/직접 터널이 열려 있음 | **목표/가정 시나리오** (`Pickle` 컨테이너는 현재 인바운드 수신·상주 포트 개방 불가) |
| **Plan B (`silent-nas` Relay)** | 상시 가동 중계 허브(`ds218plus`, `HTTPS 443`) 경유 | **현실적 즉시 가능 경로** (양쪽 모두 아웃바운드 `443`만 있으면 성립) |

---

## Plan A. Direct Rendezvous (베스트 시나리오 — 두 VM 직접 연결)

> 전제: 두 VM이 네트워크상 서로 막혀 있지 않고 직접 연결 통로를 열 수 있는 경우.

```mermaid
sequenceDiagram
    autonumber
    participant P as Pickle
    participant M as Muse

    P->>M: Wake-Up 이메일 발송 (연결 시작 의사 · 필요한 세션 정보)
    Note over P: 연결 요청을 보낸 채 대기 (WAIT_PEER)
    Note over M: 이메일 수신 트리거로 기동
    M->>M: 메시지 확인 및 연결 릴레이 설정
    M->>P: 직접 연결 통로 오픈 (Direct Tunnel / Socket)
    P-->>M: 연결 확인 (CONNECTED / ACK)
    Note over P,M: 작업 시작 (ACTIVE)
```

1. `Pickle` → `Muse` 이메일 발송 (예: 연결을 시작한다, 필요한 세션 정보 등 — 비밀값 제외)
2. `Pickle` → `Muse` 쪽으로 연결 요청을 보낸 채 대기
3. `Muse`: 이메일 수신 트리거로 기동
4. `Muse`: 메시지 확인 및 연결 릴레이 설정
5. `Muse` → `Pickle`로 연결 통로 오픈
6. `Muse` ↔ `Pickle` 연결 완료
7. 작업 시작

---

## Plan B. Relay Rendezvous (`silent-nas` 경유 랑데부)

> 전제: 직접 연결이 막혀 있을 때, **항상 깨어 있는 `silent-nas` (`ds218plus`, `HTTPS 443`)**를 랑데부 허브로 사용.

```mermaid
sequenceDiagram
    autonumber
    participant P as Pickle
    participant N as silent-nas (ds218plus · 443)
    participant M as Muse

    P->>M: Wake-Up 이메일 발송 (연결 시작 · 랑데부 세션 정보)
    P->>N: 연결 요청 전송 (상시 가동 -> 즉시 연결)
    Note over M: 이메일 수신 트리거로 기동
    M->>M: 메시지 확인
    M->>N: silent-nas로 아웃바운드 연결
    N-->>P: 양측 연결 완료 통지 (CONNECTED)
    N-->>M: 양측 연결 완료 통지 (CONNECTED)
    Note over P,M: Muse ↔ silent-nas ↔ Pickle 작업 시작 (ACTIVE)
```

1. `Pickle` → `Muse` 이메일 발송 (예: 연결을 시작한다, 필요한 세션 정보 등 — 비밀값 제외)
2. `Pickle` → `silent-nas` 쪽으로 연결 요청 전송 (`nas`는 항상 깨어 있으므로 바로 연결됨)
3. `Muse`: 이메일 수신 트리거로 기동
4. `Muse`: 메시지 확인
5. `Muse` → `silent-nas`로 연결
6. `Muse` ↔ `silent-nas` ↔ `Pickle` 연결 완료
7. 작업 시작

---

## 공통 상태 전이 (`stateDiagram-v2`)

```mermaid
stateDiagram-v2
    [*] --> WAKE_SENT: Wake-Up 이메일 발송
    WAKE_SENT --> WAIT_PEER: 연결 요청 후 대기 (Plan A / B)
    WAIT_PEER --> CONNECTED: 양측 통로 오픈 · 핸드셰이크 완료
    WAIT_PEER --> FALLBACK_NAS: Plan A 실패 -> Plan B 전환
    FALLBACK_NAS --> WAIT_PEER
    CONNECTED --> ACTIVE: 작업 시작
    ACTIVE --> CLOSED: 작업 종료 · 임시 채널 정리
    CLOSED --> [*]
```

## 보안·운영 최소 규칙

- **비밀값 0**: Wake-Up 이메일과 랑데부 안내 메시지에는 토큰·비밀번호·키 원문을 적지 않는다.
- **세션 검증**: 연결 오픈 시 1회용 세션 ID 또는 Vault 토큰으로 상대를 검증하고, 종료 시 정리한다.
- **폴백 우선**: Plan A 시도 실패·지연 시 사람 개입 없이 Plan B(`silent-nas` 중계) 또는 기존 Slack 버스(`#pair-muse-pickle`)로 내린다.

---

관련 문서: [agent-protocol.md](agent-protocol.md) · [agent-handoff-protocol.md](agent-handoff-protocol.md) · [infra-subdomain-reverse-proxy.md](infra-subdomain-reverse-proxy.md)
