# .github/static-checks

CI 정적 검사 워크플로(`static-checks`)가 호출하는 보조 스크립트·설정을 두는 폴더다.

- `*-baseline.txt`: 기존 레거시 위반 지문(`경로|규칙|메시지`) 목록. 새 위반만 CI에서 차단한다. 위반을 고쳤을 때의 베이스라인 줄 처리 규칙은 [git-and-repo.md §3](../../docs/agent/rules/git-and-repo.md#3-수정커밋푸시ci-절차)에 있다.
  - `shellcheck-baseline.txt`, `psscriptanalyzer-baseline.txt`: 워크플로가 직접 비교.
  - `silent-log-baseline.txt`: `.githooks/check-silent-log.sh --all`이 비교(`개수|종류|경로|...`).
- 로컬 훅 원본은 [.githooks/](../../.githooks/README.md)를 본다.
