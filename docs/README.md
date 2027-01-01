# `silent_sdk` 문서 안내 (`docs/`)

사람(`silent`님·지시자)이 읽는 문서만 두는 폴더다. 에이전트가 업무 중 읽는 설계·규칙·가이드는 전부 `.agents/` 아래에 있다(안내: [.agents/README.md](../.agents/README.md)).

## 사람·지시자 문서

| 문서 | 내용 |
| --- | --- |
| [admin-checklist.md](admin-checklist.md) | `@s1len7` 관리자 전용 체크리스트 (브랜치 보호·워크플로 수정·보안 설정·라이선스 등 협업자 권한 밖 항목) |
| [guides/shortcuts-cheatsheet.md](guides/shortcuts-cheatsheet.md) | `Win + Z` 등 자주 쓰는 단축키 (Windows·브라우저·터미널·macOS·`silent-hub` TUI) |
| [guides/concurrency.md](guides/concurrency.md) | 동시성 기초: 동기·비동기·병렬·블로킹 차이와 에이전트 위임 사례 |
| [guides/cicd-cheatsheet.md](guides/cicd-cheatsheet.md) | CI/CD 개념 정리 (CI vs CD, Mermaid 흐름도, `silent_sdk` 현재 상태) |
| [guides/release-notes-automation.md](guides/release-notes-automation.md) | 릴리스 노트·CHANGELOG 자동화 설계: timestamp 태그 유지 + 마일스톤 semver GitHub Release, `.github/release.yml`·워크플로 복사용 조각 |
| [guides/software-testing.md](guides/software-testing.md) | 소프트웨어 테스팅 기초 (`Verification`·`Validation`)와 `Pickle`/`Muse` 담당 기준 |
| [guides/web-service-connection-methods.md](guides/web-service-connection-methods.md) | 웹 서비스 연결 방식 비교 (웹훅·API 키·OAuth·기본 커넥터·MCP·브라우저 세션의 제약·장단점·토큰 소모) |
| [guides/runtime-requirements.md](guides/runtime-requirements.md) | 런타임·도구 요구사항 단일 정본 (Python·Pillow·ShellCheck·PSScriptAnalyzer·Node·Bun·Go·gh·bw, 로컬 vs CI) |
| [guides/pr-labeling-and-size.md](guides/pr-labeling-and-size.md) | PR 크기(`size/*`)·영역(`area/*`) 자동 라벨 설계: 변경 줄 수 기준·경로 매핑·`.github/labeler.yml`·워크플로 복사용 조각 |
| [guides/setup-idempotency-contract.md](guides/setup-idempotency-contract.md) | 셋업 스크립트 멱등성 계약(`--dry-run`·`-CheckOnly`·`SKIP` 종료 코드 3)과 기존 `devices/*/setup*` 지원 현황 |
| [index.html](index.html) | 외부 서비스·에이전트 의존성 관제판 (GitHub Pages, `tools/gen-llms-txt/gen_deps.py` 생성) |
| [robots.txt](robots.txt) | GitHub Pages 크롤링 차단 (`Disallow: /`) |

## GitHub Pages

- 이 저장소의 GitHub Pages는 `main` 브랜치 `/docs` 폴더를 소스로 쓴다.
- 그래서 `docs/index.html`과 `docs/robots.txt`는 이 위치에 둔다(옮기면 설정도 바꿔야 한다).
- 관제판 주소: <https://s1len7.github.io/silent_sdk/>

## 에이전트 문서 (`.agents/`)

에이전트가 읽는 문서는 모두 `.agents/`에 있다.

- 설계 근거·구조(`Why`): `.agents/architecture/` ([목차](../.agents/architecture/README.md))
- 실무 가이드·템플릿: `.agents/guides/` ([목차](../.agents/guides/README.md))
- 규칙(`How`): `.agents/rules/` ([목차](../.agents/rules/README.md))
- 실행 절차: `.agents/skills/`
- 전체 색인: [llms.txt](../llms.txt) · 구조 안내: [.agents/README.md](../.agents/README.md)
