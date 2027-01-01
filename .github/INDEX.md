# .github

GitHub Actions 워크플로와 CI 정적 검사 설정을 두는 폴더다.

## 하위 폴더

- [workflows/](workflows/) — `static-checks`, `security`, `version-tag`, `dependabot-auto-merge` 자동화 워크플로. Dependabot 패치·마이너 업데이트는 필수 검사 통과 후 자동 머지되고, 메이저 업데이트는 사람이 검토한다
- [static-checks/](static-checks/README.md) — CI 정적 검사 보조 스크립트·설정

## 저장소 규칙 (비개발자용)

- **작업 복사본 이름**: 각자 작업할 때는 `자기 GitHub 아이디/기능명` 형식으로 이름을 붙입니다. 예: `yushan610131/m11-search`. 형식이 틀리면 자동 검사가 실패해서 본문에 합칠 수 없습니다.
- **합쳐진 복사본 자동 삭제**: 승인되어 본문에 합쳐진 작업 복사본은 자동으로 지워집니다.
- **자동 검사**: 검토 요청을 올리면 이름 형식, 깨진 글자, 보안 등을 자동으로 검사합니다. 통과해야 합칠 수 있습니다.
