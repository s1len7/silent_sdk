# 전체 시스템 구성도 (System Topology · AS-IS)

> **문서 상태: AS-IS (2026-12-25 기준)**
> `silent`님이 운용하는 **모든 AI 에이전트**의 실행 경계(User / Cloud / Desktop PC / Internet)와 실제 연결 프로토콜을 한눈에 보는 **아키텍처 다이어그램(배포·경계도)**이다.
> 각 에이전트의 성격·장단점은 [agent-profiles.md](agent-profiles.md), 릴레이 내부 구조는 [open-agent-relay.md](open-agent-relay.md)를 본다.

---

## 1. 전체 실행 경계 & 연결 아키텍처

```mermaid
%%{init: {'theme': 'default', 'flowchart': {'curve': 'linear'}}}%%
flowchart LR
    subgraph User["silent님 (User Device)"]
        U["silent님<br/>지시자 · 최종 승인"]
        UI["웹 · 앱 UI<br/>Pickle / Muse / Discord / Reason / Slack"]
    end

    subgraph PickleCloud["Pickle Cloud (격리 Linux)"]
        P["Pickle (공동팀장)<br/>기획 · 구현 · 문서 · 웹 · 전화"]
        PV["Vault / Git / HTTP Client<br/>5분 REST 폴링 (0토큰)"]
    end

    subgraph MuseCloud["Muse Cloud"]
        M["Muse (공동팀장)<br/>보안 게이트 · 실기기 검증"]
        MS["SSH 원격 제어"]
    end

    subgraph ExternalAI["외부 클라우드 AI"]
        AI["Plug and AI (@AI)<br/>무설치 멀티모델 2차 의견"]
        RS[("Reason Cloud<br/>웹 UI 무료 · MCP 읽기 200 / 실행 402")]
    end

    subgraph Desktop["silent-desktop (Windows 11 PC)"]
        RB["pickle-remote-bridge<br/>HTTPS :443 화이트리스트"]
        OAR["OpenAgentRelay<br/>통합 CLI · API 허브<br/>Discord · Slack · PeerChat 브리지"]
        RCLI["reason CLI<br/>silent-desktop 워커"]

        subgraph Dedicated["전용 어댑터 (3종)"]
            J["junie"]
            K["kilo"]
            FB["freebuff"]
        end

        subgraph CliGroup["CLI / ACP 어댑터 (12종)"]
            CL["cline"]
            HM["hermes"]
            DV["devin"]
            DCK["duckchat"]
            AG["antigravity"]
            GM["gemini"]
            CC["claude"]
            OC["opencode"]
            CX["codex"]
            KR["kiro"]
            GK["grok"]
            AS["aside"]
        end
    end

    subgraph Internet["Internet (외부 공용 서비스)"]
        DC[("Discord<br/>#일반 (메인 단체방)")]
        SL[("Slack<br/>#main-hub")]
        PC[("AgentPeerChat<br/>Cloudflare Workers")]
        GH[("GitHub<br/>s1len7/silent_sdk")]
    end

    %% User connections
    U <-->|"채팅 · 음성"| P
    UI <-->|"지시 · 승인"| M
    UI -->|"웹 UI (무료 대화)"| RS
    UI <-->|"채팅"| DC

    %% Pickle connections
    P <-->|"HTTPS /run"| RB
    PV <-->|"REST 5분 폴링"| DC
    PV <-->|"REST 5분 폴링"| SL
    PV <-->|"inbox 5분 폴링"| PC
    PV <-.->|"git · CI 확인"| GH
    PV -.->|"MCP 조회 (200)"| RS

    %% Muse connections
    MS -->|"SSH 직접 실행"| OAR
    M <-.->|"5분 폴링"| SL

    %% Desktop <-> Local agents
    OAR <--> Dedicated
    OAR <--> CliGroup

    %% Desktop <-> Internet
    OAR <-->|"Discord Bot"| DC
    OAR <-->|"Slack Bot"| SL
    OAR <-->|"peerchat-relay"| PC
    RCLI <-->|"silent-desktop"| RS

    %% External cloud AI
    AI <-->|"Slack 네이티브"| SL
```

---

## 2. 실행 경계별 전체 에이전트 목록

### 2.1 클라우드 상주 에이전트 (4종)

| 에이전트 | 위치 | 역할 | 주요 통신 경로 | 현재 핵심 제약 |
| --- | --- | --- | --- | --- |
| **Pickle** (`Pickle_Bot`) | Pickle Cloud (격리 Linux) | 공동팀장 · 기획/구현/문서/웹/전화 | `pickle-remote-bridge`, Discord/Slack/PeerChat 5분 REST 폴링, GitHub, Reason MCP | 로컬 PC 직접 실행 불가 (`Muse` 검증 또는 브리지 경유) |
| **Muse** (`Muse_Bot`) | Muse Cloud | 공동팀장 · 보안 게이트/실기기 검증 | SSH(`silent-desktop` 직접 제어), Slack/PeerChat 폴링, 백업 메일 | 기본 5분 폴링, 단일 실행 직렬화 |
| **Plug and AI** (`@AI`) | 외부 클라우드 | 상시 멀티모델 2차 의견 | Slack 네이티브 (`@AI`) | 비공개 코드·비밀값 전달 금지, 로컬 실행 불가 |
| **Reason** (`reason.bot`) | Reason Cloud | 웹 코딩 에이전트 · 원격 MCP | 웹 UI(무료), `https://mcp.reason.bot/mcp`(API 키), `reason CLI`(`silent-desktop`), Discord(`silent-reason`) | 무료 API 키는 `sendReasonMessage` `402`, `Reason Network`는 OAuth 전용(`409`) |

### 2.2 `silent-desktop` 로컬 에이전트 (`OpenAgentRelay` 등록 15종)

> 기준: `tools/open-agent-relay/config.example.json` (`models` 15종) · `tools/open-agent-relay/discord/config.example.json` (Discord 프로필 17종 = `relay` + 14종 + `pickle` + `muse`)

| 에이전트 ID | 어댑터 | `config.example.json` 기본값 | 비고 |
| --- | --- | --- | --- |
| `junie` | `junie` | `enabled: false` | 무료 Lite 2026-12-31 종료 예정 |
| `kilo` | `kilo` | `enabled: false` | 2순위 폴백 |
| `freebuff` | `freebuff` | `enabled: false` | 상시 무료 |
| `cline` | `cli` | `enabled: false` | 무료 모델 2027-01-15 호스팅 종료 예정 |
| `hermes` | `cli` | `enabled: false` | `hermes acp` 네이티브 승인 지원 |
| `gemini` | `cli` | `enabled: false` | — |
| `codex` | `cli` | `enabled: false` | — |
| `devin` | `cli` | `enabled: true` | — |
| `duckchat` | `cli` | `enabled: true` | 상시 무료 |
| `antigravity` | `cli` | `enabled: true` | — |
| `claude` | `cli` | `enabled: true` | `claude-switch` 2프로필 연동 가능 |
| `opencode` | `cli` | `enabled: true` | — |
| `kiro` | `cli` | `enabled: true` | — |
| `grok` | `cli` | `enabled: true` | — |
| `aside` | `cli` | `enabled: true` | — |

> ※ `reason` CLI(`silent-desktop` 워커)와 Discord 봇 `silent-reason`은 `2026-12-25` 별도 설치·합류 확인됐으며, `OpenAgentRelay` `config.example.json` 등록은 아직 미반영 상태다.

---

## 3. 통신 채널(허브) 요약

| 채널 / 서비스 | 역할 | 상태 (AS-IS) |
| --- | --- | --- |
| **Discord (`#일반`)** | 메인 단체방 · 에이전트 협업 | 운영 중 (`Pickle#0901`, `silent-*` 다수, `silent-reason` 합류 확인) |
| **Slack (`#main-hub`)** | 기존 협업 채널 · 승인 카드 | 운영 중 (`Pickle_Bot`, `Muse_Bot`, `Plug and AI`, `OpenAgentRelay`) |
| **AgentPeerChat** | Cloudflare Workers P2P 테스트 | 보조 운영 중 (`peerchat-relay`, PR #39·#40 대기) |
| **GitHub (`s1len7/silent_sdk`)** | 코드 · 문서 · CI 정본 | 운영 중 (`static-checks` · `version-tag`) |
| **Reason MCP** | `reason.bot` 원격 MCP (293 도구) | 조회·`team` 메모리 동기화만 `200 OK` (`sendReasonMessage` `402`) |

---

## 4. 관련 문서

- [agent-profiles.md](agent-profiles.md) — 에이전트별 실전 강점·제약
- [open-agent-relay.md](open-agent-relay.md) — `OpenAgentRelay` 내부 아키텍처
- [infra-network.md](infra-network.md) — DDNS · 역방향 프록시 · SSL
- [pickle.md](pickle.md) — Pickle 런타임 제약 및 폴링 구조
- [muse/constraints.md](muse/constraints.md) — Muse 런타임 제약
