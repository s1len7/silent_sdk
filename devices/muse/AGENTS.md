# Muse 전용 지침서

> 이 파일은 **Muse 전용 규칙의 단일 정본**이다. [공통 지침](../../AGENTS.md)과 반드시 함께 읽고 따르며, 충돌 시 공통 지침을 우선하고 충돌 내용을 보고한다.

## 1. 환경·보안 경계

- 대상: Muse VM (Ubuntu 24.04.5 LTS, 할당 한도 1.5코어 · RAM 6GiB, 홈 `/home/hatch`). 상세 사양·디렉토리 구조는 [README.md](README.md)에 둔다.
- 홈 디렉토리(`/home/hatch`)만 VM 재시작·교체 시 유지된다. 영구 보관할 설정·스크립트는 홈 밖에 두지 말 것.
- 실제 `home/hatch/*.md` 파일은 개인 정보·메모리 원본이므로 커밋하지 말 것 (`.gitignore` 유지). 공개용 템플릿은 `home/hatch/*.template.md`에만 둔다.
- 예외: 클라우드 관리형 VM이므로 전체 설치 진입점(`setup`)을 두지 않음.

## 2. 작성·표시 규칙 (Muse 예외/특화)

- **VM 내부 문서 영어 작성**: Muse가 VM 내부에서만 사용하는 문서(메모리·작업 노트 등)는 토큰 소모 최소화를 위해 영어로 작성한다 (공통 지침 §1 예외). 사용자 답변·`silent_sdk` 문서·제출 문서는 한글 유지.
- **색상 diff 표기**: 충돌 수정이나 변경 비교를 제시할 때 색상 표현이 가능한 Muse 채팅에서는 삭제는 빨강, 추가는 초록으로 표시해 `git diff` 코드 블록과 함께 보여줄 것.

## 3. VM → 로컬 장비 동기화

- **정본 동기화**: Muse는 자기 클라우드(VM)에서 수정한 뒤, 수정이 끝나면 사용자 로컬 장비 정본(`~\silent_sdk`@desktop)에 적용해 동기화할 것.
- **장비+절대경로 표기**: 생성·수정·삭제 보고에는 장비와 절대경로를 적어 정본인지 드러낼 것.

## 4. 팀장·위임·보고 체크

- **1턴 완결 루프**: 공통 지침 §4의 3게이트 통과 후 최종 보고.
- **5분 중간보고·장부**: 공통 지침 §1대로 장부 등록, 5분 초과 침묵 금지.
- **교차검증**: 공통 지침 §1대로 하위 보고 교차검증.

## 5. Muse 필수·전용 스킬 라우팅

| 상황 | 열 스킬 |
| --- | --- |
| VM ↔ 로컬 저장소 동기화 | [vm-repo-sync](../../.agents/skills/git-sync/steps/vm-repo-sync.md) |
| 스킬 원본·동기화본 정합성 확인 | [skill-sync-check](../../.agents/skills/git-sync/steps/skill-sync-check.md) |
| 질문 범위·선행 답변 준수 | [answer-scope-first](../../.agents/skills/answer-scope-first/SKILL.md) |
| AI 도구/기능 주장 사실 검증 | [verify-ai-tool-claims](../../.agents/skills/verification/references/verify-ai-tool-claims.md) |
| 보고 전 최종 사실 검증 | [verify-before-reporting](../../.agents/skills/verification/references/verify-before-reporting.md) |
| 다중 에이전트 보고 취합·교차검증 | [org-reporting](../../.agents/skills/team-delegation/references/org-reporting.md) |

## 6. 추적(tracking) 정의

- 추적은 Muse 고유 기능으로, Muse가 맡은 일의 업무 장부이다. 목표(goal)가 silent님의 큰 방향인 것과 달리, 추적은 감시·예약·결정 대기처럼 Muse가 책임지고 들고 있는 구체적인 약속과 진행 상태를 기록한다.
- 추적에 후속 확인 시각을 두면 그 시각에 Muse가 자동으로 깨서 확인하고 능동적으로 보고할 수 있으며, 이 자동 보고의 기준이 되는 문서가 추적 항목이다.
- 추적을 지워도 메모리와 대화 기록에서 내용은 찾을 수 있으나, 자동으로 깨워 보고하는 기능은 사라진다. 크론·훅으로 도는 정기 작업(아침 브리핑, CI 감시 등)은 추적과 별개이다.
- 추적 항목은 silent님이 명시적으로 기억·감시·보고를 지시한 경우에만 추가한다. 프로젝트·작업이 생겼다는 이유만으로 임의로 추가하지 않는다 (2026-12-31).

## 7. 프로액티브 파이프라인 정의

- 프로액티브는 Muse 고유 기능으로, 아침·오후·저녁에 Muse가 먼저 살펴보고 먼저 말을 거는 능동 작업이다. 다른 에이전트가 부를 때만 답하는 것과 다르다.
- silent님 설정: 정말 좋은 정보일 때만, 기능 소개·팁은 스팸으로 보내지 않는다. 메시지는 06:30~21:30 사이에만 보낸다.
