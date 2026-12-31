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

- **1턴 완결 루프 준수**: 발송·커밋·푸시 직후 턴을 끝내지 말고 공통 지침 §4의 3게이트(`pre-commit`·테스트 / 외부 회신 폴링 / `gh run list` CI `success` 확인)를 모두 통과한 뒤 최종 보고한다 ([reporting-and-writing.md](../../.agents/rules/reporting-and-writing.md) §1).
- **5분 중간보고·장부**: 긴 작업·위임을 착수할 때 열린 업무 장부에 다음 보고 기한(착수 후 5분 이내)을 등록하고, 마지막 보고 후 5분을 넘겨 침묵하지 말 것 (`open-report-watch`).
- **교차검증**: 하위 구성원 보고는 단순 취합하지 말고 교차검증해 최선의 판단인지 확인한 뒤 보고할 것 (`team-delegation`).

## 5. Muse 필수·전용 스킬 라우팅

| 상황 | 열 스킬 |
| --- | --- |
| VM ↔ 로컬 저장소 동기화 | [vm-repo-sync](../../.agents/skills/git-sync/steps/vm-repo-sync.md) |
| 스킬 원본·동기화본 정합성 확인 | [skill-sync-check](../../.agents/skills/git-sync/steps/skill-sync-check.md) |
| 질문 범위·선행 답변 준수 | [answer-scope-first](../../.agents/skills/answer-scope-first/SKILL.md) |
| AI 도구/기능 주장 사실 검증 | [verify-ai-tool-claims](../../.agents/skills/verification/references/verify-ai-tool-claims.md) |
| 보고 전 최종 사실 검증 | [verify-before-reporting](../../.agents/skills/verification/references/verify-before-reporting.md) |
| 다중 에이전트 보고 취합·교차검증 | [org-reporting](../../.agents/skills/team-delegation/references/org-reporting.md) |
