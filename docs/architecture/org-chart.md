# AI 에이전트 조직도 (정본)

> **단일 정본 (Single Source of Truth)**: 직책(`지시자` · `팀장` · `부팀장` · `팀원`)과 현재 담당 에이전트 매핑은 **이 문서 한 곳에만** 적는다.
> 다른 문서·규칙·스킬에서는 담당자 이름을 직책에 하드코딩하지 않고 직책명만 쓰며, 조직 개편 시 이 문서의 **2층 매핑 표와 Mermaid 노드**만 수정한다.

## 한눈에 보는 조직 운영 흐름

| 단계 | 무엇을 하나 | 볼 문서 |
| --- | --- | --- |
| 1. 원칙·경계 | 교차검증 보고 의무, `~/silent_sdk` 기본 실행, **표준 소통 채널** | `AGENTS.md` |
| 2. 직책·채널 | 누가 `팀장`·`부팀장`·`팀원`인지, 어느 채널에서 논의하는지 | **이 문서** (`org-chart.md`) |
| 3. 팀원 실행 | 호출·스레드 맥락, 브랜치 격리, UTF-8·보안, `tmp/reports/` | `team-member-guide.md`(`.silent/rules/team-member-guide.md`) |
| 4. 취합·보고 | `3.1 팀원 → 3.2 부팀장 → 3.3 팀장 → 지시자` 순서·수도코드 | `org-reporting.md`(`.agents/skills/team-delegation/references/org-reporting.md`) |
| 5. 작성 양식 | 서면 파일용 · 채팅 응답용 · 채널 공지용(`[공지]`) | [agent-report-template.md](../guides/agent-report-template.md) |

![조직 보고 흐름 플로우차트](images/org-reporting-flowchart.svg)

## 표준 소통 채널

`"누구와 논의해 줘"`처럼 채널을 지정하지 않은 에이전트 간 협의·보고는 **항상 1순위(Discord `#hub-main`)**에서 진행한다.

| 우선순위 | 채널 | 용도 |
| --- | --- | --- |
| **1순위 (표준)** | **Discord `#hub-main`** | 기본 에이전트 협업·논의·보고 채널 (별도 지정 없으면 무조건 사용) |
| 2순위 | Slack `#main-hub` | Discord 미연동·장애 시, 또는 Slack 전용 봇(`Plug and AI`) 호출 시 |
| 3순위 | `AgentPeerChat` | 외부/테스트 연동 확인 등 명시적 요청 시 |

> 다른 채널이 필요할 때는 **지시자가 채널을 명시한 경우** 또는 **1순위 장애·대상 미연동 시**에만 내려가며, 전환 사유를 함께 남긴다.

## 채널명 명명법 및 비대화 방지

- **명명법** (`영문 소문자 + 숫자 + 하이픈`, 한글·공백 금지):
  - `hub-main`: 전사 표준 소통 채널 (기본 1순위, Discord `#hub-main`)
  - `ops-<주제>`: 운영·장애·릴레이 (`ops-relay`, `ops-desktop`)
  - `proj-<프로젝트>`: 프로젝트 전용 (`proj-m11`, `proj-speaker`)
  - `pair-<직책A>-<직책B>`: 2인 협의 (또는 `pair-<에이전트A>-<에이전트B>`)
  - `archive-YYYY-MM-<원래이름>`: 마감·동결된 옛 채널
- **비대화·토큰 낭비 방지**:
  - 답장·후속 논의는 무조건 스레드(`reply` / `thread_ts`)에 작성한다.
  - 에이전트 기본 읽기 상한은 **스레드 본문 + 직전 10건** (전체 이력 덤프 금지).
  - 일일 회전 기준: 매일 `04:00 KST`에 전날 메시지를 백업하고, **200건 초과 또는 1주 경과** 채널은 **삭제하지 않고** `archive-YYYY-MM-<원래이름>`으로 이름만 바꾼 뒤 새 채널을 만든다 (단순 백업·회전은 0토큰 스크립트로 처리, 상세 절차: `.agents/skills/messaging-ops/references/channel-ops.md`).
  - 기존 상세 절차: [agent-handoff-protocol.md](agent-handoff-protocol.md)

## 조직도 (1층 직책 / 2층 현재 발령)

```mermaid
%%{init: {'theme': 'base', 'flowchart': {'curve': 'stepAfter'}, 'themeVariables': {'lineColor': '#64748B', 'fontSize': '14px'}}}%%
flowchart TB
    S["지시자<br/>silent님"]

    S --> L1["팀장<br/>Muse (Muse_Bot)"]
    S --> L2["부팀장 · 대표 피클<br/>Pickle (Pickle_Bot / @si***)"]

    L1 --> M["로컬·클라우드 팀원 (CLI 에이전트)"]
    L2 --> M

    L2 --> P["하위 구성원 피클 (병렬)"]
    P --> P1["@sj***<br/>구성원 피클"]
    P --> P2["@da***<br/>구성원 피클"]
    P --> P3["@ke***<br/>구성원 피클"]

    M --> C1["네이티브 로컬 CLI (~/silent_sdk 직접)<br/>Cline · Hermes · OpenCode · Kilo<br/>Junie · Freebuff · Kiro · Grok · Codex · Antigravity · Copilot CLI"]
    M --> C2["클라우드 위임 · 하이브리드<br/>Devin · Reason"]
    M --> C3["웹/브라우저 변환형 (특수 제약)<br/>Aside (브라우저·샌드박스) · DuckChat (웹채팅→CLI)"]
    M --> C4["채팅 앱 네이티브 (CLI 아님)<br/>Plug and AI (Slack @AI)"]

    classDef ceo fill:#0F172A,stroke:#0F172A,color:#FFFFFF
    classDef lead fill:#DBEAFE,stroke:#2563EB,color:#1E3A8A
    classDef group fill:#F1F5F9,stroke:#94A3B8,color:#334155
    classDef leaf fill:#FFFFFF,stroke:#CBD5E1,color:#0F172A
    classDef highlight fill:#FEF3C7,stroke:#D97706,color:#92400E
    classDef member fill:#FFFBEB,stroke:#F59E0B,color:#92400E
    class S ceo
    class L1,L2 lead
    class M group
    class C1,C2,C3,C4 leaf
    class P highlight
    class P1,P2,P3 member
```

## 팀원 분류 기준 (실행 형태·특수 제약)

| 그룹 | 소속 | 특징 및 핵심 제약 |
| --- | --- | --- |
| 네이티브 로컬 CLI | `Cline`, `Hermes`, `OpenCode`, `Kilo`, `Junie`, `Freebuff`, `Kiro`, `Grok Build`, `Codex`, `Antigravity`, `Copilot CLI` | PC에서 직접 실행 (`~/silent_sdk` 접근 기본 가능; `Copilot CLI`는 GitHub 맥락 보조·SSH 헤드리스 불가). 개별 한도·모바일·데이터 정책은 [agent-profiles.md](agent-profiles.md) 참조 |
| 클라우드 위임 · 하이브리드 | `Devin`, `Reason` | `Devin`: 클라우드 위임(무료 등급 비공개 코드 금지) · `Reason`: 웹/원격 MCP + 로컬 `reason CLI` 워커 혼합 |
| 웹/브라우저 변환형 | `Aside`, `DuckChat` | `Aside`: 브라우저·샌드박스 기반(읽기 경로·셸 제약 큼) · `DuckChat`: Duck.ai 웹 채팅을 CLI 브리지로 변환 |
| 채팅 앱 네이티브 (CLI 아님) | `Plug and AI` | Slack 내부 상주(`@AI`), 로컬 파일·셸 실행 불가, 비공개 코드·비밀값 전달 금지 |

## 현재 발령 매핑

| 구분 | 직책 | 담당업무 | 담당자 | 핵심 책임 |
| --- | --- | --- | --- | --- |
| 1층 (불변) | 지시자 | 지시자(지시, 총괄) | `silent`님 | 업무 지시, 최종 의사결정·승인·결재 |
| 2층 (매핑) | 팀장 | 팀장 | `Muse` (`Muse_Bot`) | 보안 게이트, 실기기 검증, 부팀장+팀원 최종 교차검증 및 보고 |
| 2층 (매핑) | 부팀장 | 부팀장 · 대표 피클 | `Pickle` (`Pickle_Bot` / `@si***`) | 기획·구현 리드, 팀원 보고 1차 취합·교차검증 (`04:00 KST` 리셋) |
| 2층 (매핑) | 구성원 피클 | 하위 구성원 피클 (병렬) | `@sj***` · `@da***` · `@ke***` | 대표 피클 위임 업무 수행 (병렬 조사·초안·제작 등), 상세 위임 경계는 [pickle.md](../../.silent/rules/agents/pickle.md) §2 참조 |
| 2층 (매핑) | 파트장 | 채널·자동화 파트 | 정: `Hermes` / 부: `Junie` | 채널 일일 백업·아카이브(삭제 금지)·회전·API 자동화 (절차: `.agents/skills/messaging-ops/references/channel-ops.md`, 담당 교체 시 이 칸만 수정) |
| 2층 (매핑) | 파트장 | 로컬·구현 파트 | 정: `OpenCode` / 부: `Cline` | `desktop` 로컬 셸·PowerShell 실기기 디버깅 및 구현 패치 |
| 2층 (매핑) | 파트장 | 분석·검수(QA) 파트 | 정: `Antigravity` / 부: `Kiro` | 코드·설정 누락 탐지, 구조·회귀 리뷰 및 사전 검수 |
| 2층 (매핑) | 팀원 | 나머지 에이전트 | CLI·클라우드 에이전트 (`Copilot CLI` 포함) | `~/silent_sdk`에서 작업 수행, 근거 기반 `[착수/중간/최종보고]` 제출 ([상세 프로파일·한도·모바일](agent-profiles.md)) |

> 부팀장 응답 불가·토큰 소진 시 팀장이 부팀장 1차 취합과 기획·구현까지 차순위 대행한다.

## 실행 장비 메모 — 노트북 `550xda`

팀원 분류의 네이티브 로컬 CLI가 도는 장비 하나로, 세부 사양·셋업 정본은 [devices/550xda/README.md](../../devices/550xda/README.md)다.

| 장비 폴더 | 기기 | OS | 설치된 CLI·에이전트 | 셋업 정본 |
| --- | --- | --- | --- | --- |
| `550xda` | Samsung 550XDA (Celeron 6305 · RAM 8GB · NVMe 128GB + SATA SSD 256GB) | Windows 10 Pro Education (64-bit) | `OpenCode`(`generic-windows` lite 프로필 포함) · `Kilo`(Reason Network 팀 합류) | [devices/550xda/README.md](../../devices/550xda/README.md) |

- 셋업 구성: `generic-windows` lite 프로필 + Tailscale + Node.js + Kilo + Wake-on-LAN + 최적화 + 자동로그인 + Reason Network + TailRemote(원격 데스크톱 호스트).
