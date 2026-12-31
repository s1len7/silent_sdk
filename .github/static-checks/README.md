# .github/static-checks

CI 정적 검사 워크플로(`static-checks`)가 호출하는 보조 스크립트·설정을 두는 폴더다.

- `*-baseline.txt`: 기존 레거시 위반 지문(`경로|규칙|메시지`) 목록. 새 위반만 CI에서 차단하고, 위반을 고치면 해당 줄을 같은 변경에서 지운다.
  - `shellcheck-baseline.txt`, `psscriptanalyzer-baseline.txt`: 워크플로가 직접 비교.
  - `silent-log-baseline.txt`: `.githooks/check-silent-log.sh --all`이 비교(`개수|종류|경로|...`).
- 로컬 훅 원본은 [.githooks/](../../.githooks/README.md)를 본다.
