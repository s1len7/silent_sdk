# CHANGELOG

`silent_sdk` `main`에 병합된 PR을 기준으로 주요 마일스톤을 정리한다. 모든 항목은 실제 병합 기록에서 확인한 사실만 적는다.

- **범위**: 병합된 PR `#1`–`#79` (2026-12-27 ~ 2027-01-02 UTC). PR 번호는 <https://github.com/s1len7/silent_sdk/pull/번호>로 열 수 있다.
- **태그**: `main` 푸시마다 [version-tag.yml](.github/workflows/version-tag.yml)이 CalVer `vYYYY.MM.DD.HHMM` lightweight 태그를 자동으로 찍는다(2027-01-02 기준 누적 919개, 최신 `v2027.01.02.0101`). GitHub Release는 아직 없다([release-notes-automation.md](docs/guides/release-notes-automation.md)).
- 처음 합류한 사람·에이전트용 요약은 [docs/guides/quickstart.md](docs/guides/quickstart.md)를 본다.

## Added

### silent-hub · M11 파일 브라우저

- M11 Phase 1: 읽기 전용 파일 검색·선택·정렬·드라이브 전환·미리보기 (`#15`, 테스트 목록 `#16`)
- M11 Phase 2: TUI·웹 공용 안전 파일 쓰기 (`#19`)
- M11 Phase 3: `agent-bridge`를 통한 CLI 에이전트 연동 (`#32`)

### silent-hub · scrcpy 폰 연결

- scrcpy 연결 방식에 전체·다중 선택·단일 연결 모드 추가 (`#67`)
- `connect-scrcpy.sh` 추가로 macOS/Linux 연결 스크립트 정렬 (`#68`)
- TUI·웹 공용 `Phones` 페이지로 scrcpy 연결 관리 (`#78`)

### 도구 · 자동화

- `silent-log` 로그 회전(1 MB × 3개, 14일 보존)과 작업 재시작 3회 상한 (`#57`)
- `remote-mcp` 선택형 컴팩트 응답(`?compact=1`)과 도구 그룹 필터 (`#65`), 컴팩트 stderr에서 무해한 `control-chat-ui` 워커 로그 제외 (`#71`)
- `repo-doctor --env` 사전 점검과 `--check-env-example` 드리프트 검사 (`#49`)
- Linux 장비용 멱등 Tailscale 셋업 (`#70`)

### 정본 · 스키마

- 포트 대장 `config/ports.md` (`#46`)
- 봇·자동화 계정 대장 `config/bots.md` (`#55`)
- 환경변수·러너 대장 `config/env.md`·`config/runners.md` (`#77`)
- `tools/silent-hub/tray-config.schema.json`과 `/health` 공통 5필드 기준 계약 (`#50`)
- `.editorconfig`, `tmp/<작업명>/` 격리·7일 TTL 규칙, 런타임 요구사항 표 (`#47`)

## Changed

- 슬래시 명령을 모두 `.agents/skills/` 스킬로 통합(이름 유지용 별칭 스킬 포함) (`#59`)
- 표준 위치가 아닌 `.agents/` 폴더를 `docs/agent/`·`docs/architecture/`·`docs/guides/` 아래로 이동 (`#52`)
- 스킬 설명 축소, 긴 `SKILL.md`를 `references/`로 분리, 브랜치 규칙 정렬 (`#41`)
- 작은 도구들을 통합하고 `tools/README.md` 동기화 (`#37`)
- 중복 PR 템플릿 제거, 영문 커밋 메시지 검사 강화, PR 규칙 추가 (`#30`)
- `git-sync` pull 단계에서 자동 `stash` 제거, 겹치면 중단 (`#58`)
- 에이전트 지침 구조 정리: `SOUL.md`·`IDENTITY.md`·`SECURITY.md` 정책 분리 (`#25`), `AGENTS.md`·규칙 중복 제거 (`#20`), `answer-scope-first` 한국어 재작성 (`#33`), 능동적 자동화·재발방지 원칙 추가 (`#24`)

## Fixed

- **silent-hub**
  - 트레이 감시 프로세스 이름 필터링과 브리지 매칭 보강 (`#9`)
  - 매크로 오류 처리·BOM 파싱·다이제스트 검사 강화 (`#11`), Macros 화면 이탈 시 남은 확인 프롬프트 정리 (`#14`)
  - stop 플래그 경로 정렬과 tray-config 리더의 BOM 허용 (`#18`)
  - M11 목록 응답용 루트 세대 가드 (`#26`), 페이지 하이라이트·개요 새로고침·mac 훅 문구 정리 (`#34`)
  - 웹 페이지 선택 상태 통합과 음성 상태 우선 표시 (`#22`)
  - YouTube 재생과 위젯 창 실행 경로 통일 (`#44`), 광고 건너뛰기 감시의 Chrome 위젯 매칭·라벨 제외 (`#73`)
  - `agent-bridge` 기본 포트 정렬(`8787` → `14674`)과 `remote-mcp` 바인딩 문서화 (`#56`)
  - 프로젝트 플러그인 조회를 저장소 루트에서 실행, TUI 페이지 메시지 초기화 (`#21`)
- **장비·도구**
  - 데스크톱 샌드박스 단계 로그 초기화와 TODO 정리 (`#10`)
  - Remote Bridge 작업 재시작을 3회로 제한 (`#72`)
  - 셋업 모듈 12개에 `SKIP` 처리 추가 (`#61`)
  - `list-skills`가 루트 락의 프로젝트 스코프 스킬을 external로 분류하던 문제 (`#17`)
  - 9탭 레이아웃에 맞지 않던 낡은 테스트 갱신 (`#13`)

## Docs

- `CONTRIBUTING.md` 3분 온보딩과 아키텍처 개요 다이어그램 (`#35`)
- 관리자 전용 체크리스트 `docs/admin-checklist.md` (`#36`)
- 루트 README 상단 정리와 릴리스 노트·CHANGELOG 자동화 설계 (`#38`)
- PR 크기·영역 라벨 설계와 셋업 멱등성 계약 문서 (`#51`)
- 오픈소스 출처·라이선스 정본: 런타임 요구사항 20종 열 추가 (`#64`), 업스트림 스킬 15종 (`#69`), compose 컨테이너 이미지 53종 (`#74`), 장비·스킬·`tools/` 의존성 121건 (`#75`)
- `AGENTS.md` 문서 라우팅 보완과 죽은 링크 수정 (`#8`), 슬래시 명령 색인 추가 (`#12`), README에 새어 있던 지침을 정본 규칙으로 이전 (`#60`, `#76`)
- `AGENTS.md`·규칙 문서 정리와 기준 보강: 라우팅 표·링크 정리 (`#20`, `#23`), Muse 채널 공지 예외 (`#27`), 로컬 훅 문구 (`#28`), `answer-scope-first` 한국어 재작성 (`#33`), silent-hub 기본 탑재 기준 (`#43`, `#66`), `SILENT_SDK_DIR` 경로 규칙 (`#45`), 운영 신뢰성 기준 (`#48`), 리팩터 호환 규칙 (`#62`), 오픈소스 출처·라이선스 보고 규칙 (`#63`)
- `silent-hub` M11 Phase 1 테스트 목록 (`#16`), `pickle-ui.md`로 Pickle GUI 기능 표 이동 (`#31`)
- 루트 `.env.example`에 누락된 환경변수 8개 문서화 (`#53`), 관리자 결정 기록 (`#54`), TODO의 낡은 `stt.py` 경로 수정 (`#40`), 기능 변경 시 관련 README 동시 갱신 규칙 (`#6`)
- `tools/README.md` 정리 마무리와 회귀 테스트 추가 (`#79`)

## Security

- `.coderabbit.yaml` 추가, 모든 워크플로 `uses:`를 커밋 SHA로 고정, CodeQL·lychee 워크플로 추가 (`#42`)
- Dependabot github-actions 업데이트: `gitleaks/gitleaks-action` 2 → 3 (`#1`), `actions/checkout` 4 → 7 (`#2`), `actions/setup-python` 5 → 7 (`#3`)
