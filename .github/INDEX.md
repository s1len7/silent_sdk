# .github

GitHub Actions 워크플로와 CI 정적 검사 설정을 두는 폴더다.

## 하위 폴더

- [workflows/](workflows/) — GitHub Actions 워크플로 7개: `static-checks`(push · PR 정적 검사) · `security`(gitleaks · bandit · agentaudit · zizmor) · `codeql`(CodeQL 분석) · `lychee`(주 1회 · 수동 외부 링크 검사) · `silent-sdk-bot`(이슈 · PR 생성 시 `triage` 라벨 · 안내 댓글) · `version-tag`(`main` 푸시 CalVer 태그) · `dependabot-auto-merge`(Dependabot 패치 · 마이너 자동 승인 · 머지, 메이저는 사람 검토). 실행 조건 · 권한 · 결과 표는 [config/bots.md](../config/bots.md)
- [static-checks/](static-checks/README.md) — CI 정적 검사 보조 스크립트·설정

## 저장소 규칙 (비개발자용)

- **작업 복사본 이름**: 각자 작업할 때는 `자기 GitHub 아이디/기능명` 형식으로 이름을 붙입니다. 예: `yushan610131/m11-search`. 형식이 틀리면 자동 검사가 실패해서 본문에 합칠 수 없습니다.
- **합쳐진 복사본 자동 삭제**: 승인되어 본문에 합쳐진 작업 복사본은 자동으로 지워집니다.
- **자동 검사**: 검토 요청을 올리면 이름 형식, 깨진 글자, 보안 등을 자동으로 검사합니다. 통과해야 합칠 수 있습니다.
