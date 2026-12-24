# `silent_sdk` 문서 안내 (`docs/`)

`silent_sdk`의 아키텍처·에이전트 협업·셋업·인프라 문서를 한곳에서 찾는 목차입니다.

## 전체 연결 구조

```mermaid
flowchart LR
    U[사용자<br/>silent님] --> S[Slack #main-hub]
    S --> P[Pickle]
    S --> M[Muse]
    S --> R[Relay<br/>slack-relay]
    R --> OAR[OpenAgentRelay<br/>단일 중계기]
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
| `pickle-*` | `Pickle` 전용 제약·폴링 | `pickle-constraints.md`, `pickle-slack-polling.md` |
| `muse-*` | `Muse` 전용 스케줄러·운용 | `muse-current-scheduler.md` |
| `setup-*` | 장비 셋업·로그 수집·포맷 | `setup-log-reporting.md`, `setup-log-format.md` |
| `infra-*` | 네트워크·DDNS 등 기반 인프라 | `infra-ddns.md` |

## 1. 공통 에이전트 (`agent-*`)

- [agent-free-quota-resets.md](architecture/agent-free-quota-resets.md) — 무료 한도·리셋 시각(KST)·예약작업 지원·데이터 학습 약관·`as-is` 우선순위 통합표
- [agent-auto-resume.md](architecture/agent-auto-resume.md) — 한도 소진·오류 후 자동 작업 재개(Auto-Resume) 알고리즘
- [agent-profiles.md](architecture/agent-profiles.md) — 에이전트 역할 및 프로필
- [agent-slack-stack.md](architecture/agent-slack-stack.md) — Slack 공통 포트·미들웨어·에이전트 어댑터 스택 구조
- [agent-relay-tool-approval.md](architecture/agent-relay-tool-approval.md) — `OpenAgentRelay` 공통 도구 실행·승인 게이트 설계안 (초안)
- [agent-protocol.md](architecture/agent-protocol.md) — 에이전트 간 협업 규칙
- [agent-handoff-protocol.md](architecture/agent-handoff-protocol.md) — 작업 인계(Handoff) 규칙
- [agent-rendezvous-protocol.md](architecture/agent-rendezvous-protocol.md) — 에이전트 실시간 호출·랑데부·핸드셰이크 프로토콜 (`REQ → ACK → DONE`)
- [agent-scheduler.md](architecture/agent-scheduler.md) — 공통 스케줄러 설계
- [agent-workspace-structure.md](architecture/agent-workspace-structure.md) — 워크스페이스 디렉터리 구조
- [agent-conversation-storage.md](architecture/agent-conversation-storage.md) — 대화 기록 저장 구조
- [agent-group-chat-benchmark.md](architecture/agent-group-chat-benchmark.md) - 봇 단톡방 서비스 벤치마킹, 레이더 그래프 HTML 포함
- [.agents/rules/README.md](../.agents/rules/README.md) — 루트 `AGENTS.md`의 how 상세 절차 목차
- [agent-procedures/devices/](agent-procedures/devices/) — 장비별 `AGENTS.md`의 how 상세 절차 원문 (장비마다 파일 하나)

## 2. 특정 에이전트 전용 (`pickle-*` / `muse-*`)

- [pickle-constraints.md](architecture/pickle-constraints.md) — `Pickle` 격리 컨테이너 제약(허용 포트·보안·스케줄)
- [pickle-slack-polling.md](architecture/pickle-slack-polling.md) — `Pickle` 5분 슬랙 폴링 수도코드
- [muse-constraints.md](architecture/muse-constraints.md) — `Muse` 런타임 제약(승인·안전 검사·네트워크·스케줄)
- [muse-current-scheduler.md](architecture/muse-current-scheduler.md) — `Muse` 현재 스케줄러 구조
- [muse-agents-md-sync.md](architecture/muse-agents-md-sync.md) — `Muse` 원격 에이전트 지침서(AGENTS.md) 동기화 알고리즘
- [muse-compact-procedure.md](architecture/muse-compact-procedure.md) — `Muse` compact(자동요약) 수행 후 작업 절차
- [muse-operating-procedure.md](architecture/muse-operating-procedure.md) — `Muse` 전용 절의 how 상세 절차 원문

## 3. 셋업·인프라 (`setup-*` / `infra-*`)

- [setup-log-reporting.md](architecture/setup-log-reporting.md) — 셋업 실패 로그 자동 수집·전송 설계
- [setup-log-format.md](architecture/setup-log-format.md) — 로그 공통화 설계 초안 (logfmt 원본 + 사람용 변환 표시)
- [infra-ddns.md](architecture/infra-ddns.md) — DDNS 역할 분담 및 관리 구조
- [infra-subdomain-reverse-proxy.md](architecture/infra-subdomain-reverse-proxy.md) — Synology DSM 서브도메인 역방향 프록시·SSL 인증서 설정 절차

## 4. 가이드·템플릿 (`docs/guides/`)

- [guides/README.md](guides/README.md) — 작성 가이드·템플릿 목록
- [agent-announcement-template.md](guides/agent-announcement-template.md) — 슬랙·디스코드 등 에이전트 협업 채널 공지사항 기본 양식
- [markdown-visual-cheatsheet.md](guides/markdown-visual-cheatsheet.md) — GitHub Markdown 시각 문법(Mermaid·Alerts·접기·트리·외부 툴 한계) 치트시트

## 5. 진행 목록 및 관련 문서

- [todo.md](todo.md) — 개선 작업 목록
- 관련 저장소 문서: [devices/desktop/README.md](../devices/desktop/README.md) · [tools/open-agent-relay/README.md](../tools/open-agent-relay/README.md)
