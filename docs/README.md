# `silent_sdk` 문서 안내 (`docs/`)

사람(`silent`님·지시자)이 읽는 문서와, 에이전트 운영 안내(`docs/agent/`·`docs/architecture/`·`docs/guides/`)를 함께 두는 폴더다. 에이전트 스킬은 업계 표준 위치인 `.agents/skills/`에, 저장소 전용 에이전트 설정 원본은 `.silent/`에 둔다(안내: [.agents/README.md](../.agents/README.md) · [.silent/README.md](../.silent/README.md) · [docs/agent/README.md](agent/README.md)).

## 사람·지시자 문서

| 문서 | 내용 |
| --- | --- |
| [guides/github-tips.md](guides/github-tips.md) | GitHub 기능 치트시트 (Secrets·Actions·Pages·Issues 등 기능을 쉬운 말로, `silent_sdk` 사용 여부와 함께 자주 쓰는 순 정리) |
| [guides/quickstart.md](guides/quickstart.md) | 1분 퀵스타트 치트시트 (시작점·정본 레지스트리·오픈소스 출처·슬래시 명령·훅·로컬 동기화/PR 흐름) |
| [admin-checklist.md](admin-checklist.md) | `@s1len7` 관리자 전용 체크리스트 (브랜치 보호·워크플로 수정·보안 설정·라이선스 등 협업자 권한 밖 항목) |
| [guides/shortcuts-cheatsheet.md](guides/shortcuts-cheatsheet.md) | `Win + Z` 등 자주 쓰는 단축키 (Windows·브라우저·터미널·macOS·`silent-hub` TUI) |
| [guides/concurrency.md](guides/concurrency.md) | 동시성 기초: 동기·비동기·병렬·블로킹 차이와 에이전트 위임 사례 |
| [guides/cicd-cheatsheet.md](guides/cicd-cheatsheet.md) | CI/CD 개념 정리 (CI vs CD, Mermaid 흐름도, `silent_sdk` 현재 상태) |
| [guides/release-notes-automation.md](guides/release-notes-automation.md) | 릴리스 노트·CHANGELOG 자동화 설계: timestamp 태그 유지 + 마일스톤 semver GitHub Release, `.github/release.yml`·워크플로 복사용 조각 |
| [guides/software-testing.md](guides/software-testing.md) | 소프트웨어 테스팅 기초 (`Verification`·`Validation`)와 `Pickle`/`Muse` 담당 기준 |
| [guides/web-service-connection-methods.md](guides/web-service-connection-methods.md) | 웹 서비스 연결 방식 비교 (웹훅·API 키·OAuth·기본 커넥터·MCP·브라우저 세션의 제약·장단점·토큰 소모) |
| [guides/runtime-requirements.md](guides/runtime-requirements.md) | 런타임·도구 요구사항 단일 정본 (Python·Pillow·ShellCheck·PSScriptAnalyzer·Node·Bun·Go·gh·bw, 로컬 vs CI) |
| [guides/container-images-oss.md](guides/container-images-oss.md) | compose가 쓰는 컨테이너 이미지 53종의 공식 사이트·GitHub 저장소·라이선스 단일 표 |
| [guides/pr-labeling-and-size.md](guides/pr-labeling-and-size.md) | PR 크기(`size/*`)·영역(`area/*`) 자동 라벨 설계: 변경 줄 수 기준·경로 매핑·`.github/labeler.yml`·워크플로 복사용 조각 |
| [guides/setup-idempotency-contract.md](guides/setup-idempotency-contract.md) | 셋업 스크립트 멱등성 계약(`--dry-run`·`-CheckOnly`·`SKIP` 종료 코드 3)과 기존 `devices/*/setup*` 지원 현황 |
| [guides/tools-and-devices-oss.md](guides/tools-and-devices-oss.md) | 장비 셋업 도구·스킬 애드온·`tools/` 의존성 121건 오픈소스 출처(공식 사이트·GitHub·라이선스) 단일 정본 |
| [index.html](index.html) | 외부 서비스·에이전트 의존성 관제판 (GitHub Pages, `tools/gen-llms-txt/gen_deps.py` 생성) |
| [robots.txt](robots.txt) | GitHub Pages 크롤링 차단 (`Disallow: /`) |

## GitHub Pages

- 이 저장소의 GitHub Pages는 `main` 브랜치 `/docs` 폴더를 소스로 쓴다.
- 그래서 `docs/index.html`과 `docs/robots.txt`는 이 위치에 둔다(옮기면 설정도 바꿔야 한다).
- 관제판 주소: <https://s1len7.github.io/silent_sdk/>

## 에이전트 문서

에이전트 자산은 성격에 따라 `.agents/`(표준 위치)·`.silent/`(저장소 전용 설정 원본)·`docs/`(사람 문서·설계 근거·가이드)로 나뉜다.

- 최상위 규칙·경계·핵심 라우팅: [AGENTS.md](../AGENTS.md)
- 공통 성격·정체성·사용자 협업 선호·도구 규칙: [SOUL.md](../SOUL.md) · [IDENTITY.md](../IDENTITY.md) · [USER.md](../USER.md) · [TOOLS.md](../TOOLS.md) · [SECURITY.md](../SECURITY.md)
- 에이전트 작업 공간(`.agents/`): [.agents/README.md](../.agents/README.md)
- 실행 절차(스킬): `.agents/skills/` ([목차](../.agents/skills/README.md))
- 규칙(`How`): `.silent/rules/` ([목차](../.silent/rules/README.md))
- 슬래시 커맨드: `.agents/skills/` 스킬로 통합(`/<명령>` 트리거, 별칭 포함) ([목차](../.agents/skills/README.md))
- 서브에이전트·출력 스타일: `.silent/agents/` ([목차](../.silent/agents/README.md)) · `.silent/output-styles/` ([목차](../.silent/output-styles/README.md))
- 저장소 전용 에이전트 설정 원본 구성: [.silent/README.md](../.silent/README.md)
- 저장소 공용 메모리: `.silent/memory/` ([목차](../.silent/memory/README.md))
- 설계 근거·구조(`Why`): `docs/architecture/` ([목차](architecture/README.md))
- 실무 가이드·템플릿: `docs/guides/` ([목차](guides/README.md))
- 전체 색인: [llms.txt](../llms.txt) · 3분할 구조 안내: [docs/agent/README.md](agent/README.md)
