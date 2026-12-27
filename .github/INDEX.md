# .github

GitHub Actions 워크플로와 CI 정적 검사 설정을 두는 폴더다.

## 하위 폴더

- [workflows/](workflows/) — `static-checks`, `security`, `version-tag`, `dependabot-auto-merge` 자동화 워크플로. Dependabot 패치·마이너 업데이트는 필수 검사 통과 후 자동 머지되고, 메이저 업데이트는 사람이 검토한다
- [static-checks/](static-checks/README.md) — CI 정적 검사 보조 스크립트·설정
