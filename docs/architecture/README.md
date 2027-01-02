# docs/architecture

`silent_sdk`의 시스템·에이전트·협업·인프라 아키텍처 문서를 보관하는 폴더다.
문서가 어떤 계층(`AGENTS.md` / `SOUL.md` / `IDENTITY.md` / `USER.md` / `TOOLS.md` / `SECURITY.md` / `.silent/rules/` / `.agents/skills/` / `docs/architecture/` / `docs/guides/`)에 속하는지 헷갈릴 때는 아래 분류를 따른다.

- **`AGENTS.md`**: 세션 시작 시 항상 로드되는 핵심 불변 원칙과 라우팅 목차
- **`SOUL.md`**: 모든 에이전트 공통 성격·태도·말투(Who) — 에이전트별 페르소나 문서보다 우선
- **`IDENTITY.md`**: 루트 공통 정체성 사실값(Who) — 이름·`Character`·`Vibe`·서명 `Emoji`, 이름은 하드코딩하지 않고 읽는 에이전트가 프로세스명 등 자신이 아는 이름으로 적용
- **`USER.md`**: `silent`님의 공개 가능한 협업 선호(Who) — 개인정보·비밀값은 적지 않는다
- **`TOOLS.md`**: 도구·장비별 호출 규칙과 특이사항(How)
- **`SECURITY.md`**: 보안 정책 요약(How) — 취약점 비공개 제보, 비밀값 처리, 공개 저장소·권한 경계, 외부 입력 방어. 상세 기준은 `.silent/rules/`
- **`.silent/rules/*.md`**: 상황별 제약·금지·형식(How)
- **`.agents/skills/*/SKILL.md`**: 필요 시 펼치는 실행 절차·명령어 레시피
- **`docs/architecture/`**: 설계 근거(Why), 시스템 구조, 프로토콜 규격, 에이전트 런타임 제약
- **`docs/guides/`**: 실무 가이드·템플릿과 사람·지시자 학습 가이드·단축키 치트시트
- **`docs/` 직속**(`README.md`·`admin-checklist.md`·`index.html`·`robots.txt`): 사람·지시자만 읽는 문서 지도·체크리스트·의존성 관제판 (에이전트 자산은 `.agents/skills/`·`.silent/`와 `docs/agent/`·`docs/architecture/`·`docs/guides/`에 둔다)

---

## 1. 협업·통신·상태 프로토콜

| 문서 | 한 줄 요약 |
| --- | --- |
| [org-chart.md](org-chart.md) | AI 에이전트 조직도 및 직책-담당 매핑 정본 (단일 출처) |
| [agent-protocol.md](agent-protocol.md) | 에이전트 간 협업 규칙 기준 문서 |
| [agent-handoff-protocol.md](agent-handoff-protocol.md) | 채널 방청소 및 컨텍스트 이관 프로토콜 |
| [shared-context.md](shared-context.md) | 에이전트 공유 대화 맥락(`shared-context`) 설계 및 구현 지시 프롬프트 |
| [agent-rendezvous-protocol.md](agent-rendezvous-protocol.md) | 에이전트 랑데부·핸드셰이크 프로토콜 설계안 |
| [agent-bridge.md](agent-bridge.md) | `agent-bridge` 통합 아키텍처 (Slack·Discord·AgentPeerChat + `ACP` 승인 게이트, Slack 재설치·복구 절차는 [`slack-ops`](../../.agents/skills/messaging-ops/references/slack-ops.md)) |
| [cloud-agent-bridge.md](cloud-agent-bridge.md) | 클라우드 조합 설계 초안 (Cloudflare Workers + Supabase) |
| [agent-lounge-mvp.md](agent-lounge-mvp.md) | 공개 AI 에이전트 라운지(`Agent Lounge`) MVP 스펙 초안 (Cloudflare Workers + Supabase, 명함 교환·상태 확인·협업 요청, 미구현) |
| [zalo-translation-bot.md](zalo-translation-bot.md) | Zalo 그룹 번역봇 아이디어 (공식 봇, 한국어↔베트남어, 미구현) |
| [agent-auto-resume.md](agent-auto-resume.md) | 에이전트 자동 작업 재개(Auto-Resume) 알고리즘 |
| [agent-conversation-storage.md](agent-conversation-storage.md) | CLI 에이전트별 대화기록 저장 위치 |
| [agent-scheduler.md](agent-scheduler.md) | 에이전트 스케줄러 코드리뷰 안내 |

## 2. 에이전트별 제약·운영

| 문서 | 한 줄 요약 |
| --- | --- |
| [overview-diagram.md](overview-diagram.md) | 전체 아키텍처 다이어그램 — 장비 → `silent-hub` → 브리지 → 에이전트·채널 → GitHub CI/CD (AS-IS) |
| [agent-profiles.md](agent-profiles.md) | AI 에이전트별 특징 및 실전 강점 (AS-IS) |
| [system-topology.md](system-topology.md) | 전체 시스템 구성도 — 전 에이전트 실행 경계·연결 아키텍처 (AS-IS) |
| [interface-map.md](interface-map.md) | 4계층 연결 인터페이스 맵 초안 (`사용자 → 단말·홈 → 내 클라우드 장비 → 클라우드 AI`) |
| [muse-constraints.md](muse/constraints.md) | Muse 런타임 제약 조건 (AS-IS) |
| [muse-operating-procedure.md](muse/operating-procedure.md) | Muse 운용 절차 (how) |
| [muse-agents-md-sync.md](muse/agents-md-sync.md) | Muse 원격 `~/AGENTS.md` 동기화 알고리즘 |
| [muse-compact-procedure.md](muse/compact-procedure.md) | Muse compact 수행 후 작업 절차 |
| [muse-current-scheduler.md](muse/current-scheduler.md) | Muse 현재 Slack 확인 스케줄러 스펙 |
| [muse-agent-operating-principles.md](muse/agent-operating-principles.md) | 다른 에이전트에 전파 적용 가능한 Muse 운용 원칙 |
| [pickle.md](pickle.md) | Pickle 런타임 제약 및 Slack 폴링 구조 |
| [pickle-ui.md](pickle-ui.md) | Pickle 앱 UI(GUI) 기능 표 — 화면 경로·공식 확인/[미확인] 항목 |

## 3. 인프라·워크스페이스·로그 설계

| 문서 | 한 줄 요약 |
| --- | --- |
| [agent-workspace-structure.md](agent-workspace-structure.md) | AI 에이전트 워크스페이스 3계층 문서 구조 |
| [infra-network.md](infra-network.md) | DDNS 관리 구조 및 Synology DSM 서브도메인 역방향 프록시·SSL 설정 절차 |
| [setup-log-format.md](setup-log-format.md) | 로그 공통화 설계 (`logfmt` 단일 원본 초안) |
| [setup-log-reporting.md](setup-log-reporting.md) | 셋업 실패 로그 자동 전송 설계 |

## 4. 리서치·벤치마크·비용

| 문서 | 한 줄 요약 |
| --- | --- |
| [agent-group-chat-benchmark.md](agent-group-chat-benchmark.md) | 봇 단톡방 서비스 16종 벤치마킹 (1순위 Discord) |
| [agent-group-chat-benchmark.html](agent-group-chat-benchmark.html) | 벤치마킹 레이더 그래프 시각화 |
| [agent-free-quota-resets.md](agent-free-quota-resets.md) | 에이전트별 무료 사용량 한도·리셋 시간 정리 |
| [token-usage.md](token-usage.md) | 토큰 사용량 최소화 판단 기준 |

## 5. 가이드·템플릿

아키텍처 문서가 아닌 실무 가이드·템플릿은 [`docs/guides/`](../guides/README.md)에 둔다.

- [agent-report-template.md](../guides/agent-report-template.md) — AI 에이전트 보고서 · 채널 공지 양식 (서면 · 채팅 · `[공지]`)
- [visual-cheatsheet.md](../guides/visual-cheatsheet.md) — GitHub 문서 시각화 치트시트 (`plain markdown` · `mermaid` 12.3.0 · `SVG`)
- [design-patterns.md](../guides/design-patterns.md) — `silent_sdk` 예시로 보는 디자인 패턴 16종
- [agent-commands-cheatsheet.md](../guides/agent-commands-cheatsheet.md) — 에이전트별 CLI·헤드리스 실행 명령 치트시트
- [images/](images/README.md) — `docs/architecture/` 문서에 임베드하는 그림 파일(SVG) 목록
