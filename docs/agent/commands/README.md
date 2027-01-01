# 슬래시 커맨드 목록

`docs/agent/commands/*.md`의 슬래시 커맨드 정의를 모은 색인이다. Claude Code 전용 형식의 원본이며, 다른 에이전트도 해당 절차가 필요할 때 이 목록에서 찾아 읽는다. 설명은 각 파일 frontmatter의 `description`, 없으면 본문 첫 줄을 그대로 옮긴다.

| 커맨드 | 설명 |
| --- | --- |
| [`/18`](18.md) | 강한 질책을 한 것이며 /prevent를 수행한다 (/prevent 별칭) |
| [`/agent-status`](agent-status.md) | 전 에이전트의 온라인 상태와 사용량·회복 시점을 한 표로 보여 준다 |
| [`/audit-docs`](audit-docs.md) | silent_sdk 문서의 깨진 상대 링크, 계층 배치, 중복, 시각화 누락을 읽기 전용으로 전수 점검한다 |
| [`/audit-readme`](audit-readme.md) | 장비 README의 형식과 타 장비 문서와의 일치를 대조한다 |
| [`/audit-rules`](audit-rules.md) | 지침서에서 규칙·스킬로 이어지는 트리거 구멍을 점검한다 |
| [`/audit-secrets`](audit-secrets.md) | 공개 파일에 비밀값·개인정보가 노출됐는지 감사한다 |
| [`/audit-telemetry`](audit-telemetry.md) | 설치 모듈의 텔레메트리·광고 차단 설정이 빠졌는지 점검한다 |
| [`/briefing`](briefing.md) | 아침 브리핑을 수동으로 실행한다 |
| [`/ci`](ci.md) | 최근 실패한 GitHub Actions CI 로그의 핵심 원인만 짧게 요약한다 |
| [`/commit`](commit.md) | 지정한 묶음을 커밋·푸시하고 CI까지 확인한다 |
| [`/delegate-prompt`](delegate-prompt.md) | 자연어 지시문을 Objective / How / How to report 위임 프롬프트로 다듬는다 |
| [`/device-status`](device-status.md) | 전 장비의 접속·부하·핵심 프로세스 상태를 한 표로 보여 준다 |
| [`/diff-html`](diff-html.md) | 현재 변경을 폰용 색상 diff HTML로 만들어 첨부한다 |
| [`/fix-issue`](fix-issue.md) | Investigate and fix GitHub issue $ARGUMENTS. |
| [`/gh`](gh.md) | gh CLI로 GitHub 이슈·PR을 조회·처리한다 |
| [`/git-sync`](git-sync.md) | 로컬과 원격 main을 양방향으로 수렴시킨다 (따라잡기, 병합, 충돌 해결, 푸시, CI 확인까지 원샷) |
| [`/init-dir`](init-dir.md) | silent_sdk 하위 폴더를 초기화한다 (README.md, 조건부 AGENTS.md/.gitkeep/.gitignore, 훅 검증) |
| [`/new-skill`](new-skill.md) | metadata 표준을 포함한 새 스킬(SKILL.md) 기본 템플릿을 생성한다 |
| [`/open-work`](open-work.md) | 착수 후 닫히지 않은 열린 업무를 점검한다 |
| [`/pend`](pend.md) | /pending-commits 별칭 |
| [`/pending-commits`](pending-commits.md) | 커밋 대기 목록을 기능별로 묶어 보여 준다 (별칭 /pend) |
| [`/prevent`](prevent.md) | 실수·장애 지적 시 재발방지대책안을 만들어 승인받는다 |
| [`/qa`](qa.md) | 정적(Pickle) / 동적(Muse) 테스트 체크리스트를 실행·정리한다 |
| [`/quota-check`](quota-check.md) | 무료 모델·에이전트의 한도·종료일·도구 호출 가능 여부를 점검한다 |
| [`/resolve-conflict`](resolve-conflict.md) | 진행 중인 병합 충돌만 해결한다 |
| [`/signup-service`](signup-service.md) | 무료 서비스에 가입하고 키를 발급받아 Vaultwarden에 저장한다 |
| [`/summon`](summon.md) | Discord 허브에 에이전트를 소집해 작업을 분배하고 취합한다 |
| [`/todo`](todo.md) | TODO.md 미완료 현황·추천(/todo), origin/main 근거 대조(/todo sync), 완료 항목 Completed 이동 |
