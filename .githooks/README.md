# .githooks

커밋 전 로컬 자동 검사 훅과 보조 스크립트를 두는 폴더다.

## 주요 파일

| 파일 | 역할 |
| --- | --- |
| `commit-msg` | 새 커밋 메시지 검사: 한글 깨짐(모지바케) 차단, 한글·CJK 문자 금지(영문 전용). 주석 줄(`core.commentChar`, 기본 `#`), GitHub가 만든 `Merge …`·`Revert "…"` 제목 줄, `git commit -v`의 스커시저 줄 아래 diff는 예외이며 과거 커밋은 다시 쓰지 않는다 |
| `pre-commit` | 한글 깨짐, BOM, 백업 파일, PSScriptAnalyzer, ShellCheck, 헤드리스 실행, 안전 보고, 새 폴더 `README.md` 누락 등 일괄 검사 |
| `post-merge` | Windows에서 pull 뒤 바뀐 브리지 코드에 해당하는 예약 작업만 재시작 (`tools/silent-hub/agent-bridge/restart-changed-bridges.ps1` 호출, 끄기: `SILENT_SDK_SKIP_BRIDGE_RESTART=1`) |
| `check-headless.sh` | 콘솔 창을 띄우는 실행 패턴 차단 |
| `check-duplicate-files.sh` | 같은 이름 스크립트 중복 시 공용 모듈 검토 경고 (차단 안 함) |
| `check-dir-readme.sh` | 새로 추가된 디렉터리에 `README.md`가 없으면 커밋 차단 |
| `check-llms-txt.sh` | 루트 `llms.txt`(`gen_llms_txt.py`)와 `docs/index.html`(`gen_deps.py`)이 생성기 출력과 일치하는지 검사 |
| `check-rename-residue.sh` | 삭제된 파일 이름(확장자 제외)이 추적 파일에 남아 있으면 커밋 차단 (`README`·`SKILL`처럼 규격 고정 파일명은 제외) |
| `check-skill-metadata.sh` | `SKILL.md` metadata(author·origin)·`.agents/skills/README.md` 목록 등록·`skills-lock.json`과 스킬 README 최신성(`list_skills.py --check`) 검사 |
| `check-message-format.sh` | 외부 발신 메시지 양식 검사: `[Pickle] ` 접두사 누락·금지 태그(`@everyone`·`@here` 등)·대괄호 없는 접두사 리터럴을 Python 소스에서 찾는다. `message_format`을 import한 파일만 접두사 검사 대상(opt-in)이고 `tools/silent-hub/`도 이관을 마쳐 레거시 경로 allowlist는 비어 있다. 테스트 파일은 allowlist. `--all`은 CI용 |
| `check-silent-log.sh` | 셋업 스크립트의 `tools/silent-log` 사용, 도구의 직접 로그 파일 쓰기, 스테이징된 코드의 `print`·`Write-Host`·`echo` 우회와 무음 `except`·빈 `catch {}` 검사. `--all`(CI)은 추적 중인 전체 파일을 `.github/static-checks/silent-log-baseline.txt`와 비교해 베이스라인에 없는 새 위반만 차단 |
| `check-shellcheck.sh` / `check-psscriptanalyzer.ps1` / `check-safety-report.sh` / `check-setup-registration.sh` |  |
