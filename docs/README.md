# `silent_sdk` 문서 안내 (`docs/`)

`silent_sdk`의 아키텍처·에이전트 협업·셋업·인프라 문서를 한곳에서 찾는 목차입니다.

## 전체 연결 구조

```mermaid
flowchart LR
    U[사용자<br/>silent님] --> S[Discord #hub-main]
    S --> P[Pickle]
    S --> M[Muse]
    S --> R[Relay<br/>discord-bridge]
    R --> OAR[agent-bridge<br/>단일 중계기]
    OAR --> CLI[Junie · Kilo · Freebuff<br/>Cline · Devin · OpenCode · ...]
    OAR --> HTTP[OpenAI 호환 API<br/>Vaaya · FreeLLMAPI · LiteLLM]
    M --> Q[Auto-Resume 큐<br/>SilentAgentAutoResumePoll]
    Q --> OAR
```

> 에이전트별 직책·역할은 [agent-profiles.md](architecture/agent-profiles.md)를 단일 정본으로 봅니다.

## 파일명 규칙

| 접두어 | 대상 | 예시 |
| --- | --- | --- |
| `agent-*` | 공통 에이전트 규칙·한도·협업 | `agent-free-quota-resets.md`, `agent-auto-resume.md` |
| `pickle.md` | `Pickle` 전용 제약·폴링 | `pickle.md` |
| `muse-*` | `Muse` 전용 스케줄러·운용 | `muse/current-scheduler.md` |
| `setup-*` | 장비 셋업·로그 수집·포맷 | `setup-log-reporting.md`, `setup-log-format.md` |
| `infra-*` | 네트워크·DDNS·역방향 프록시 등 기반 인프라 | `infra-network.md` |

## 1. 공통 에이전트 (`agent-*`)

- [agent-free-quota-resets.md](architecture/agent-free-quota-resets.md) — 무료 한도·리셋 시각(KST)·예약작업 지원·데이터 학습 약관·`as-is` 우선순위 통합표
- [agent-auto-resume.md](architecture/agent-auto-resume.md) — 한도 소진·오류 후 자동 작업 재개(Auto-Resume) 알고리즘
- [agent-profiles.md](architecture/agent-profiles.md) — 에이전트 역할 및 프로필
- [agent-bridge.md](architecture/agent-bridge.md) — `agent-bridge` 통합 아키텍처 (Discord·Slack·AgentPeerChat 입구 + `ACP` 승인 게이트)
- [shared-context.md](architecture/shared-context.md) — Discord·Slack·AgentPeerChat·네이티브 CLI 공유 대화 맥락 설계 및 다른 에이전트 구현 지시 프롬프트
- [agent-protocol.md](architecture/agent-protocol.md) — 에이전트 간 협업 규칙
- [agent-handoff-protocol.md](architecture/agent-handoff-protocol.md) — 작업 인계(Handoff) 규칙
- [agent-rendezvous-protocol.md](architecture/agent-rendezvous-protocol.md) — 에이전트 실시간 호출·랑데부·핸드셰이크 프로토콜 (`REQ → ACK → DONE`)
- [agent-scheduler.md](architecture/agent-scheduler.md) — 공통 스케줄러 설계
- [agent-workspace-structure.md](architecture/agent-workspace-structure.md) — 워크스페이스 디렉터리 구조
- [agent-conversation-storage.md](architecture/agent-conversation-storage.md) — 대화 기록 저장 구조
- [agent-group-chat-benchmark.md](architecture/agent-group-chat-benchmark.md) - 봇 단톡방 서비스 벤치마킹, 레이더 그래프 HTML 포함
- [.agents/rules/README.md](../.agents/rules/README.md) — 루트 `AGENTS.md`의 how 상세 절차 목차

## 2. 특정 에이전트 전용 (`pickle-*` / `muse-*`)

- [pickle.md](architecture/pickle.md) — `Pickle` 격리 컨테이너 제약 및 5분 슬랙 폴링 수도코드
- [muse-constraints.md](architecture/muse/constraints.md) — `Muse` 런타임 제약(승인·안전 검사·네트워크·스케줄)
- [muse-current-scheduler.md](architecture/muse/current-scheduler.md) — `Muse` 현재 스케줄러 구조
- [muse-agents-md-sync.md](architecture/muse/agents-md-sync.md) — `Muse` 원격 에이전트 지침서(AGENTS.md) 동기화 알고리즘
- [muse-compact-procedure.md](architecture/muse/compact-procedure.md) — `Muse` compact(자동요약) 수행 후 작업 절차
- [muse-operating-procedure.md](architecture/muse/operating-procedure.md) — `Muse` 전용 절의 how 상세 절차 원문

## 3. 셋업·인프라 (`setup-*` / `infra-*`)

- [setup-log-reporting.md](architecture/setup-log-reporting.md) — 셋업 실패 로그 자동 수집·전송 설계
- [setup-log-format.md](architecture/setup-log-format.md) — 로그 공통화 설계 초안 (logfmt 원본 + 사람용 변환 표시)
- [infra-network.md](architecture/infra-network.md) — DDNS 역할 분담·관리 구조 및 Synology DSM 서브도메인 역방향 프록시·SSL 인증서 설정 절차

## 4. 가이드·템플릿 (`docs/guides/`)

- [guides/README.md](guides/README.md) — 작성 가이드·템플릿 목록
- [agent-report-template.md](guides/agent-report-template.md) — AI 에이전트 보고서 · 채널 공지 양식 (서면 · 채팅 · `[공지]`)
- [visual-cheatsheet.md](guides/visual-cheatsheet.md) — GitHub 문서 시각화 치트시트 (`plain markdown` · `mermaid` 12.3.0 14종 · `SVG`)
- [design-patterns.md](guides/design-patterns.md) — `silent_sdk` 예시로 보는 디자인 패턴 16종
- [concurrency.md](guides/concurrency.md) — 동시성 기초: 동기·비동기·병렬·블로킹 차이와 에이전트 위임 사례
- [shortcuts-cheatsheet.md](guides/shortcuts-cheatsheet.md) — `Win + Z` 등 자주 쓰는 단축키 치트시트 (Windows·브라우저·터미널·macOS·`silent-tray` TUI)

## 5. 진행 목록 및 관련 문서

- [TODO.md](../TODO.md) — 개선 작업 목록
- [TODO-archive.md](../TODO-archive.md) — 완료(`- [x]`)된 작업 아카이브
- [devices/desktop/README.md](../devices/desktop/README.md) — desktop 셋업 안내 (상세 문서 목차: [devices/desktop/docs/README.md](../devices/desktop/docs/README.md))
- 관련 저장소 문서: [tools/silent-tray/agent-bridge/README.md](../tools/silent-tray/agent-bridge/README.md)
