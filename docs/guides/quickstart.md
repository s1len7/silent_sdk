# 1분 퀵스타트 (새 사람·에이전트용)

`silent_sdk`에 처음 들어온 사람과 AI 에이전트가 **1분 안에** 읽을 시작점·정본·작업 흐름을 한 장에 모은다. 규칙 원문은 복사하지 않고 정본을 링크한다. 충돌하면 [AGENTS.md](../../AGENTS.md)와 [.silent/rules/](../../.silent/rules/README.md)가 우선한다.

## 1. 먼저 읽을 문서

| 순서 | 문서 | 무엇이 있나 |
| --- | --- | --- |
| 1 | [AGENTS.md](../../AGENTS.md) | 최상위 원칙 · 절대 금지 · 승인 경계 · 핵심 라우팅 (항상 먼저) |
| 2 | [CONTRIBUTING.md](../../CONTRIBUTING.md) | 3분 온보딩: 클론 · 테스트 · 브랜치/PR 흐름 · 로컬 검사 |
| 3 | [runtime-requirements.md](runtime-requirements.md) | 런타임·도구 요구사항 단일 정본 (Python 3.12+, ShellCheck, PSScriptAnalyzer, `gh` 등) |
| 참고 | [SOUL.md](../../SOUL.md) · [IDENTITY.md](../../IDENTITY.md) · [USER.md](../../USER.md) · [TOOLS.md](../../TOOLS.md) · [SECURITY.md](../../SECURITY.md) | 공통 페르소나 · 정체성 · 사용자 협업 선호 · 도구 규칙 · 보안 경계 |
| 전체 지도 | [docs/README.md](../README.md) · [llms.txt](../../llms.txt) | 문서 전체 목차 · 자동 생성 색인 |

- 시스템 구조는 [overview-diagram.md](../architecture/overview-diagram.md), 최근 변경 요약은 [CHANGELOG.md](../../CHANGELOG.md)를 본다.

## 2. 정본 레지스트리 (`config/`)

같은 값을 여러 곳에 적지 않는다. 아래 문서가 각각의 **단일 정본**이므로 새로 쓰거나 바꾸면 같은 변경에서 원본과 함께 고친다.

| 정본 | 무엇을 정하나 | 바뀔 때 |
| --- | --- | --- |
| [config/ports.md](../../config/ports.md) | `tools/`·`devices/`가 열거나 노출하는 수신 포트와 충돌 | 새 서비스·포트 변경 시 원본과 함께 수정 |
| [config/bots.md](../../config/bots.md) | 저장소 봇(자동화 계정) 이름·플랫폼·역할·비밀값 **이름**·정본 위치 | 봇 추가·변경 시 |
| [config/env.md](../../config/env.md) | `tools/`·`devices/`가 읽는 환경변수 키 349개(값은 적지 않음) | 키 추가·이름 변경 시 `.env.example`과 함께 |
| [config/runners.md](../../config/runners.md) | 원샷 실행 래퍼·CLI·셋업 진입점 115개(경로·OS·실행 예·멱등성·로그) | 진입점 추가·변경 시 |
| [config/health-schema.md](../../config/health-schema.md) | 상시 HTTP 서비스 `/health` 공통 5필드 계약 (`ok`·`service`·`version`·`uptime_s`·`degraded`) | `/health` 응답 변경 시 |

## 3. 오픈소스 출처·라이선스 정본

오픈소스를 도입·사용할 때는 첫 보고에 공식 사이트·GitHub 저장소·라이선스를 함께 적는다. 이미 정리된 항목은 아래 표를 본다.

| 문서 | 범위 |
| --- | --- |
| [runtime-requirements.md](runtime-requirements.md) | 런타임·CI 도구 20종의 공식 사이트 · GitHub · 라이선스(SPDX) |
| [container-images-oss.md](container-images-oss.md) | compose가 쓰는 컨테이너 이미지 53종 |
| [tools-and-devices-oss.md](tools-and-devices-oss.md) | 장비 셋업 도구 · 스킬 애드온 · `tools/` 의존성 121건 |
| [.agents/skills/README.md](../../.agents/skills/README.md) | 업스트림 스킬 15종의 공식 사이트 · 출처/라이선스 |

## 4. 슬래시 명령과 훅

### 슬래시 명령 = 스킬 (`.agents/skills/`)

슬래시 명령은 모두 `.agents/skills/<이름>/SKILL.md` 스킬로 통합됐다. `/명령`을 받으면 추측하지 말고 해당 `SKILL.md`를 먼저 읽는다. 일부 이름은 기존 스킬을 가리키는 얇은 별칭이다.

| 슬래시 명령 | 가리키는 스킬 |
| --- | --- |
| `/18` | [prevent](../../.agents/skills/prevent/SKILL.md) |
| `/ci` | [ci-debug](../../.agents/skills/ci-debug/SKILL.md) |
| `/commit` | [git-commit-push](../../.agents/skills/git-commit-push/SKILL.md) |
| `/gh` | [github-control](../../.agents/skills/github-control/SKILL.md) |
| `/pend` | [pending-commits](../../.agents/skills/pending-commits/SKILL.md) |
| `/delegate-prompt` | [team-delegation](../../.agents/skills/team-delegation/SKILL.md) |
| `/new-skill` | [skill-creator](../../.agents/skills/skill-creator/SKILL.md) |
| `/quota-check` | [free-model-check](../../.agents/skills/free-model-check/SKILL.md) |
| `/qa` | [verification](../../.agents/skills/verification/SKILL.md) |
| 그 밖의 전체 목록 | [.agents/skills/README.md](../../.agents/skills/README.md) (68개, `list_skills.py --write` 생성) |

### 로컬 훅 (`.githooks/`)

클론한 저장소에서 한 번만 켠다.

```bash
git config core.hooksPath .githooks
```

- `pre-commit`: 깨진 한글·BOM·백업 파일·ShellCheck·PSScriptAnalyzer·링크·참조·`llms.txt` 등 변경 파일 대상 초경량 검사
- `commit-msg`: 새 커밋 메시지 한글·CJK 차단(영문 전용)
- `post-merge`: Windows에서 pull 뒤 변경된 브리지 예약 작업 재시작
- 전체 목록과 범위: [.githooks/README.md](../../.githooks/README.md)

## 5. 로컬 동기화와 PR 흐름

### 저장소 경로 (`SILENT_SDK_DIR`)

스크립트는 저장소 루트를 기본값 **`$HOME/silent_sdk/`** 로 잡고, 다른 위치(다른 드라이브·임시 클론·CI)에서는 환경변수 **`SILENT_SDK_DIR`** 로 재정의한다. 해석 순서는 `SILENT_SDK_DIR` → `SUDO_USER` 홈 → `$HOME`이다([coding-and-logging.md §11](../../.silent/rules/coding-and-logging.md)).

### 작업 순서

1. `git fetch origin main` 뒤 `git pull --ff-only origin main`으로 `main`을 최신화한다.
2. **`main`에 직접 푸시하지 않는다.** 작업 브랜치 `<GitHub 아이디>/<기능명>`(영문 소문자·숫자·하이픈)을 만든다.
3. 커밋 작성자는 `silent <20176737+s1len7@users.noreply.github.com>`, AI 공동 작성자 줄(`Co-Authored-By`)은 넣지 않는다.
4. **커밋 메시지 · PR 제목/본문 · 이슈 · 이슈 댓글은 영어로** 쓴다.
5. 커밋 전 확인(변경 파일만):

   ```bash
   sh .githooks/pre-commit <변경한 파일...>
   sh .githooks/check-links.sh <변경한 .md...>
   sh .githooks/check-references.sh .
   sh .githooks/check-doc-trees.sh
   python3 tools/gen-llms-txt/gen_llms_txt.py --check
   ```

   문서·스킬을 추가·수정해 `llms.txt`가 바뀌면 `python3 tools/gen-llms-txt/gen_llms_txt.py`로 다시 만든다.
6. `main` 대상 PR을 열고 CI와 CodeRabbit 리뷰를 확인·반영한 뒤 병합한다. 상세 절차는 [git-and-repo.md](../../.silent/rules/git-and-repo.md)와 [git-commit-push 스킬](../../.agents/skills/git-commit-push/SKILL.md)을 본다.
7. 보고는 **완료·진행 중·남은 일 = 채팅 메시지**, **제안·개선 아이디어·후속 과제 = 영문 GitHub 이슈 + 메시지에는 링크만**으로 나눠 쓴다([agent-report-template.md](agent-report-template.md) §4). `Muse` 호출은 `muse_cli` 우선·불가 시 `muse_send` 폴백이다([agent-commands-cheatsheet.md](agent-commands-cheatsheet.md) §2).

- 릴리스 태그는 `main` 푸시마다 CalVer `vYYYY.MM.DD.HHMM`이 자동으로 찍힌다. 마일스톤 릴리스 설계는 [release-notes-automation.md](release-notes-automation.md), 변경 이력은 [CHANGELOG.md](../../CHANGELOG.md)를 본다.
