# 4계층 연결 인터페이스 맵 (초안 · AS-IS)

> **문서 상태: Draft / AS-IS (2026-12-26 기준)**
> `사용자 → 단말·홈 → 내 클라우드 장비 → 클라우드 AI` 4계층 사이에서 **어떤 인터페이스와 방향(단방향/양방향)**으로 연결되는지 한눈에 보기 위한 문서다.
> 공개 저장소 원칙에 따라 실제 이메일 주소·도메인·사용자 ID는 적지 않는다.
> 전체 에이전트 실행 경계 상세는 [system-topology.md](system-topology.md), 역방향 프록시 설정은 [infra-network.md](infra-network.md)를 본다.

## 1. 연결 다이어그램 (세로 · 4계층)

```mermaid
flowchart TB
    subgraph L1["1. 사용자"]
        direction LR
        S["silent<br/>지시자"]
    end

    subgraph L2["2. 단말 · 홈"]
        direction LR
        PH["Phone<br/>(iOS)"]
        NAS["NAS<br/>(Synology)"]
        DT["Desktop<br/>(Windows 11)"]
    end

    subgraph L3["3. 내 클라우드 장비"]
        direction LR
        ORA["Oracle VM<br/>(Ubuntu)"]
        GCP["GCP VM<br/>(Ubuntu)"]
    end

    subgraph L4["4. 클라우드 AI"]
        direction LR
        P["Pickle<br/>(Cloud Linux)"]
        M["Muse<br/>(Cloud)"]
    end

    %% 세로 계층 순서 고정
    L1 ~~~ L2 ~~~ L3 ~~~ L4

    S -->|"앱 · 음성"| PH
    S -->|"VS Code · 브라우저"| DT
    S -->|"Discord · Slack · Gmail"| P
    S -->|"Discord · Slack · Gmail"| M

    PH <-->|"핸즈프리 음성 · 전화"| P
    PH <-->|"앱 채팅"| M

    ORA -->|"cron-watch HTTP 감시"| NAS
    GCP -->|"cron-watch 보조 감시"| NAS

    P -->|"HTTPS /mcp (요청)"| NAS
    M -->|"HTTPS /mcp (요청)"| NAS
    NAS -->|"리버스 프록시 HTTP :8790"| DT
    M <-->|"SSH 원격 제어"| DT

    P <-->|"Discord #hub-main (1순위)<br/>Slack #main-hub (2순위)<br/>Gmail (전용 별칭)"| M

    %% TODO(실측 검증 후 활성화): 간접 MCP(control-chat-ui) 경유 양방향 제어
    %% DT -.->|"간접 MCP: muse_send / pickle_chat_send"| M
    %% DT -.->|"control-chat-ui (legacy_focus)"| P
```

## 2. 인터페이스별 방향 요약

| 출발 | 도착 | 인터페이스 | 방향 | 용도 |
| --- | --- | --- | :---: | --- |
| `Pickle` / `Muse` | `NAS` | `HTTPS /mcp` | 단방향 (`-->`) | 외부에서 `pickle-remote-bridge` 요청 |
| `NAS` | `Desktop` | 리버스 프록시 `HTTP :8790` | 단방향 (`-->`) | TLS 종단 후 내부망 `Desktop` 전달 |
| `Muse` | `Desktop` | `SSH` | 양방향 (`<-->`) | 원격 제어·빌드·테스트 |
| `Phone (iOS)` | `Pickle` / `Muse` | 앱 · 음성 · 전화 | 양방향 (`<-->`) | 대화·음성 호출 |
| `Oracle VM` / `GCP VM` | `NAS` | `cron-watch` HTTP 헬스체크 | 단방향 (`-->`) | 외부 생존·상태 변화 감시 |
| `Pickle` | `Muse` | Discord `#hub-main` · Slack `#main-hub` · Gmail(전용 별칭) | 양방향 (`<-->`) | 표준 소통 및 비동기 깨우기 |

## 3. TODO (추후 반영)

- [ ] `control-chat-ui` 간접 MCP(`muse_send` / `pickle_chat_send`) 실측 검증 완료 시 위 `%% TODO` 주석 해제
- [ ] 클라우드 VM(`Oracle VM` / `GCP VM`) `cron-watch` 실운영 반영 후 감시 대상 확장
