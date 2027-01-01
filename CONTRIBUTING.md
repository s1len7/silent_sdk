# 기여 가이드 (CONTRIBUTING)

`silent_sdk`에 처음 합류한 사람과 AI 에이전트가 **3분 안에** 작업을 시작할 수 있게 정리한 온보딩 문서다.
상세 규칙은 여기 복사하지 않고 정본 문서를 링크한다. 충돌하면 [AGENTS.md](AGENTS.md)와 [docs/agent/rules/](docs/agent/rules/README.md)가 우선한다.

## 1. 3분 시작하기

```bash
git clone https://github.com/s1len7/silent_sdk.git
cd silent_sdk

# 커밋 전 초경량 로컬 훅 활성화 (필수)
git config core.hooksPath .githooks

# 예: 루트 테스트와 silent-hub 테스트 확인 (변경한 모듈에 맞는 것만)
python3 -m unittest discover -s tests -v
python3 -m unittest discover -s tools/silent-hub/tests
```

- 테스트는 Python 표준 라이브러리만 사용해 별도 설치 없이 돈다. **Python 3.12 이상**이 필요하다(저장소 코드가 3.12 문법을 쓴다).
- Windows에서 `python3` 명령이 없으면 `py -3`로 바꿔 실행한다.
- 로컬 훅은 `*.sh` 파일을 커밋할 때 ShellCheck 0.12.0을, `*.ps1` 파일을 커밋할 때 PowerShell과 PSScriptAnalyzer 1.25.0을 요구한다(`Install-Module PSScriptAnalyzer -RequiredVersion 1.25.0 -Scope CurrentUser -Force -SkipPublisherCheck`).
- 이미지 미리보기(`term_image.py`) 테스트 일부는 `Pillow`가 있어야 돌고 없으면 건너뛴다. 가상 환경을 만들어 같은 Python으로 설치·실행한다: `python3 -m venv .venv && . .venv/bin/activate`(Windows는 `.venv\Scripts\activate`) 후 `python -m pip install -r tools/silent-hub/requirements-tray.txt`.
- 변경 모듈에 맞는 테스트 위치는 [tests/README.md](tests/README.md), [tools/silent-hub/tests/README.md](tools/silent-hub/tests/README.md), [static-checks.yml](.github/workflows/static-checks.yml)의 `Python unit tests` 작업을 본다.
- CI의 `Python unit tests` 작업은 `tests/`, `tools/silent-hub/agent-bridge/tests/`, `tools/silent-hub/remote-mcp/tests/`, `tools/silent-hub/control-chat-ui/tests/`, `tools/cron-watch/tests/` 등을 돌지만 **`tools/silent-hub/tests`는 현재 목록에 없다.** silent-hub를 바꿨다면 로컬에서 `python3 -m unittest discover -s tools/silent-hub/tests`를 따로 돌린다.
- 무거운 전체 스캔 · 전체 테스트 · 빌드는 로컬에서 반복하지 말고 GitHub Actions에 맡긴다. 단, CI가 돌지 않는 `tools/silent-hub/tests`는 변경 범위에 맞춰 로컬에서 확인한다.

## 2. 먼저 읽을 정본 문서

| 문서 | 내용 |
| --- | --- |
| [AGENTS.md](AGENTS.md) | 최상위 원칙 · 문서 라우팅 · 작업 경계 (항상 먼저) |
| [SOUL.md](SOUL.md) · [IDENTITY.md](IDENTITY.md) | 공통 성격 · 정체성 (`Who`) |
| [SECURITY.md](SECURITY.md) | 비밀값 처리 · 공개 저장소 경계 · 취약점 비공개 제보 |
| [docs/agent/rules/README.md](docs/agent/rules/README.md) | 상황별 상세 규칙 (`How`) — Git · 검증 · 보고 · 로깅 등 |
| [docs/architecture/README.md](docs/architecture/README.md) | 설계 근거 · 시스템 구조 (`Why`) — [overview-diagram.md](docs/architecture/overview-diagram.md)부터 |
| [.agents/skills/README.md](.agents/skills/README.md) | 필요할 때 펼치는 실행 절차 · 명령 레시피 |
| [docs/README.md](docs/README.md) | 사람이 읽는 안내 · 가이드 |

## 3. 브랜치 · 커밋 · PR 흐름

1. `main`은 항상 최신 정본이다. **`main`에 직접 푸시하지 말고** 작업 브랜치를 만든다.
   - 브랜치 이름: `<GitHub 아이디>/<기능명>` (예: `yushan610131/m11-search`). 기능명은 영문 소문자 · 숫자 · 하이픈만 쓴다.
   - 작업 전후에 `git fetch origin main`으로 최신 `main`과의 차이를 확인한다.
2. 커밋 작성자는 `silent <20176737+s1len7@users.noreply.github.com>`을 쓰고, 실제 이메일은 넣지 않는다.
   ```bash
   git -c user.name="silent" -c user.email="20176737+s1len7@users.noreply.github.com" commit -m "docs(scope): concise English summary"
   ```
3. 커밋 메시지 · PR 제목 · 본문 · 이슈 · 이슈 댓글은 **영어**로 쓴다 (`.githooks/commit-msg`가 새 커밋 메시지의 한글 · CJK 문자를 막고, GitHub의 `Merge …` · `Revert "…"` 제목 줄과 주석 줄은 예외로 둔다).
4. `Co-Authored-By: Claude` 같은 **AI 공동 작성자 줄을 넣지 않는다**.
5. PR을 열 때 [PR 템플릿](.github/pull_request_template.md)을 채우고 변경 범위 · 검증 결과 · 미확인 사항을 적는다.
6. **CI와 CodeRabbit을 기다린다.** 필수 상태 검사가 통과하고 CodeRabbit 리뷰 코멘트를 확인 · 반영한 뒤에만 병합한다. 병합된 브랜치는 자동 삭제된다.
   - 필수 검사: `bash syntax, line endings, ShellCheck` · `PSScriptAnalyzer` · `docker compose config` · `broken text and headless check` · `Python unit tests` · `Secret scan (gitleaks)` · `Bandit (high severity and confidence)` · `Agent config audit (agentaudit)`
   - 함께 도는 검사: `Workflow syntax check (actionlint)` · `Workflow security audit (zizmor)` · `CodeRabbit`

## 4. 커밋 전 로컬 검사

`.githooks`에는 변경 파일만 보는 초경량 검사만 둔다. 검사 실패를 `--no-verify`로 우회하지 말고 원인을 고친다.

```bash
sh .githooks/pre-commit <변경한 파일...>   # 커밋할 파일만 검사
sh .githooks/check-links.sh <변경한 .md...>
sh .githooks/check-references.sh
sh .githooks/check-org-drift.sh
sh .githooks/check-llms-txt.sh
python3 tools/gen-llms-txt/gen_llms_txt.py --check
```

- 규칙 · 스킬 · 아키텍처 문서를 추가 · 수정하면 루트 `llms.txt`를 다시 만든다: `python3 tools/gen-llms-txt/gen_llms_txt.py` (Windows에서 `python3`가 없으면 `py -3`)
- 새 폴더를 만들면 그 폴더에 `README.md`를 둔다 (`check-dir-readme.sh`).
- 그 밖의 상세 절차는 [fast-repo-workflow](.agents/skills/fast-repo-workflow/SKILL.md) 스킬과 [git-and-repo.md](docs/agent/rules/git-and-repo.md)에 있다.

## 5. 자주 걸리는 규칙

- 새 파일 · 폴더 이름에 공백과 한글을 쓰지 않는다 (영문 · 숫자 · `-` · `_`만).
- 마크다운 문서 본문은 한글로 쓰고, 코드 · 명령 · 파일명 · 직접 인용은 원문을 유지한다.
- 비밀번호 · 토큰 · 키 · 실제 도메인/URL · 실 이메일 · 숫자 ID · 로컬 사용자 경로를 저장소에 넣지 않는다. 예시는 `.env.example` · `*.example.*`에 플레이스홀더로만 둔다.
- 작업 중 만든 임시 파일은 저장소 루트 `tmp/`에 두고 작업이 끝나면 지운다.
- 긴 규칙을 새 문서에 복사하지 말고 정본(`AGENTS.md` · `docs/agent/rules/`)을 링크한다.

## 6. 도움이 필요할 때

- 보안 취약점 · 비밀값 노출: 공개 이슈 대신 [SECURITY.md](SECURITY.md)의 비공개 제보 경로를 쓴다.
- 작업별 실행 절차: [.agents/skills/README.md](.agents/skills/README.md)
- 시스템 구조: [overview-diagram.md](docs/architecture/overview-diagram.md) · [system-topology.md](docs/architecture/system-topology.md)
- 버그 · 기능 제안: `.github/ISSUE_TEMPLATE/`의 양식을 쓴다.
