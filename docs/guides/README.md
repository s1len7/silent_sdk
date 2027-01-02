# docs/guides

아키텍처 규격이 아니라 실무 가이드·템플릿과 사람이 읽는 학습 가이드·치트시트를 보관하는 폴더다. 설계 근거·시스템 구조는 [docs/architecture/](../architecture/README.md)에 둔다.

## 에이전트 실무 가이드·템플릿

| 문서 | 한 줄 요약 |
| --- | --- |
| [agent-report-template.md](agent-report-template.md) | AI 에이전트 보고서 · 채널 공지 양식 (서면용 · 채팅 응답용 · `[공지]` · 보고 프로토콜: 상태는 메시지, 제안은 영문 이슈) |
| [visual-cheatsheet.md](visual-cheatsheet.md) | GitHub 문서 시각화 치트시트 (`plain markdown` · `mermaid` 12.3.0 14종 · `SVG`) |
| [agent-commands-cheatsheet.md](agent-commands-cheatsheet.md) | `silent_sdk` 등록 에이전트별 CLI 바이너리·헤드리스 실행 명령·설치 스크립트 한눈 표 |
| [design-patterns.md](design-patterns.md) | `silent_sdk` 실제 코드 예시로 보는 디자인 패턴 16종 (GoF 15 + 서킷 브레이커) |
| [images/](images/README.md) | 위 문서에서 임베드하는 그림 파일 (SVG) |

## 사람·지시자 학습 가이드·치트시트

| 문서 | 한 줄 요약 |
| --- | --- |
| [github-tips.md](github-tips.md) | GitHub 기능 치트시트 (Secrets·Actions·Pages·Issues 등 기능을 쉬운 말로, `silent_sdk` 사용 여부와 함께 자주 쓰는 순 정리) |
| [quickstart.md](quickstart.md) | 1분 퀵스타트: 시작 문서·정본 레지스트리(`config/`)·오픈소스 출처·슬래시 명령/훅·로컬 동기화/PR 흐름 |
| [cicd-cheatsheet.md](cicd-cheatsheet.md) | CI/CD 개념 정리 (CI vs CD, Mermaid 흐름도, `silent_sdk` 현재 상태) |
| [concurrency.md](concurrency.md) | 동시성 기초: 동기·비동기·병렬·블로킹 차이와 에이전트 위임 사례 |
| [release-notes-automation.md](release-notes-automation.md) | 릴리스 노트·CHANGELOG 자동화 설계 (timestamp 태그 + 마일스톤 semver GitHub Release) |
| [pr-labeling-and-size.md](pr-labeling-and-size.md) | PR 크기(`size/*`)·영역(`area/*`) 자동 라벨 설계 (변경 줄 수 기준·경로 매핑·`.github/labeler.yml`·워크플로 복사용 조각) |
| [runtime-requirements.md](runtime-requirements.md) | 런타임·도구 요구사항 단일 정본 (Python·Pillow·ShellCheck·PSScriptAnalyzer·Node·Bun·Go·gh·bw, 로컬 vs CI) |
| [setup-idempotency-contract.md](setup-idempotency-contract.md) | 셋업 스크립트 멱등성 계약(`--dry-run`·`-CheckOnly`·`SKIP` 종료 코드 3)과 `devices/*/setup*` 지원 현황 |
| [container-images-oss.md](container-images-oss.md) | compose가 쓰는 컨테이너 이미지 53종의 공식 사이트·GitHub 저장소·라이선스 단일 표 |
| [tools-and-devices-oss.md](tools-and-devices-oss.md) | 장비 셋업 도구·스킬 애드온·`tools/` 의존성 121건 오픈소스 출처(공식 사이트·GitHub·라이선스) 단일 정본 |
| [shortcuts-cheatsheet.md](shortcuts-cheatsheet.md) | `Win + Z` 등 자주 쓰는 단축키 (Windows·브라우저·터미널·macOS·`silent-hub` TUI) |
| [windows-practical-verification.md](windows-practical-verification.md) | Windows 11 실기 검증 체크리스트 (TUI 창 중앙 배치·Nexus 캡션 신호등·M11 최대화·탭 전환/오버레이 차단·Settings 새로고침·Sandbox Enter·Phones 페어링 미리 채우기) |
| [software-testing.md](software-testing.md) | 소프트웨어 테스팅 기초 (`Verification`·`Validation`)와 `Pickle`/`Muse` 담당 기준 |
| [web-service-connection-methods.md](web-service-connection-methods.md) | 웹 서비스 연결 방식 비교 (웹훅·API 키·OAuth·기본 커넥터·MCP·브라우저 세션의 제약·장단점·토큰 소모) |
| [muse-cli-api.md](muse-cli-api.md) | `muse-cli` v0.3.44 API·게이트웨이 프로토콜·CLI 명령 JSON 입출력·오류/재시도·457개 메서드 분류 명세 (쿠키·토큰 값·개인 VM 식별자 제외) |
