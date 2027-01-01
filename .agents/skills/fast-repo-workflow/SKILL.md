---
name: fast-repo-workflow
description: silent_sdk에서 저장소 작업·테스트·푸시가 느려지지 않게 하는 빠른 작업 흐름. 새 클론·대용량 파일 반복 열람·전체 테스트·쪼갠 연속 푸시를 피하는 4원칙과 푸시 전 체크리스트.
metadata:
  author: silent
  origin: custom
---

# 빠른 저장소 작업 흐름 (`fast-repo-workflow`)

저장소 작업이 느려지는 원인(새 클론, 대용량 파일 전체 열람, 전체 테스트, 쪼갠 연속 푸시)을 피하는 4원칙과 푸시 전 체크리스트다.

## 1. 단일 작업 트리 재사용

- 작업마다 새 클론을 만들지 말고 기존 작업 트리(`/workspace/silent_sdk`, 장비에서는 `~/silent_sdk`)를 재사용한다.
- 시작 전 `git status`로 깨끗한지 확인하고 `git fetch origin main && git pull --ff-only origin main`으로 최신화한다. 뒤처짐만 있으면 fast-forward, 양쪽이 갈렸으면 규칙([git-and-repo.md](../../../.silent/rules/git-and-repo.md))대로 병합한다.
- 푸시 직전에도 `git fetch origin main && git pull --ff-only origin main`으로 원격 최신을 반영한다.
- 미커밋 변경이 있으면 다른 작업과 겹치는지 확인하고, 자동 `stash` 없이 보고한다.

## 2. 대용량 파일은 필요한 구간만 1회 열람

- `tui.py`(1,500여 줄)나 `agent-bridge/middleware_cli_adapters.py`(920여 줄)처럼 큰 파일은 전체·반복 열람하지 않는다.
- 예전 대용량 파일은 모듈로 나뉘어 있으니 진입점 파사드 대신 바꿀 모듈을 먼저 찾는다: `core.py`(184줄 파사드 + `core_*.py` 8개 모듈), `page.html`(139줄 셸 + `page.css`·`page_*.js`), `middleware.py`(154줄 진입점 + `middleware_*.py`), `tui.py`(화면은 `tui_*.py` 9개 모듈, `tui.py`는 재수출).
- `grep -n "패턴" 파일`로 줄 위치만 찾고, `read_file`의 offset/limit이나 `sed -n 'a,bp'`로 필요한 범위만 1회 읽는다.
- 문서도 헤딩·목차 검색으로 위치를 잡은 뒤 해당 절만 읽는다.

## 3. 변경 모듈 테스트 우선

- 매번 전체 스위트(450개+ Python 테스트)를 돌리지 말고 변경된 모듈의 테스트만 먼저 실행한다(보통 1초 미만).
  - 예: `python3 -m pytest tools/silent-hub/tests/test_cli.py -q`
  - `PYTHONPATH`가 필요한 테스트는 해당 경로만 지정한다: `PYTHONPATH=tools/silent-hub python3 -m pytest ...`
- 문서·스킬만 바꾼 경우는 변경 파일 대상 `sh .githooks/pre-commit <파일...>`과 링크·스킬 메타·`llms.txt` 검사만 돌린다.
- 전체 스위트는 대규모 리팩토링·최종 점검처럼 범위가 넓을 때만 실행한다.

## 4. 묶음 푸시 + 같은 파일 병렬 수정 금지

- `.github/workflows/static-checks.yml`의 `concurrency: cancel-in-progress: true` 때문에 짧은 간격의 연속 푸시는 앞선 CI 런을 취소한다.
- 작은 수정을 쪼개 여러 번 푸시하지 말고 기능 단위로 묶어 한 번에 푸시한다.
- 병렬 작업 시 `tui.py` 같은 큰 파일이나 같은 모듈(`tui_*.py`, `core_*.py`, `page_*.js`, `middleware_*.py`)이 겹치지 않게 파일·모듈 단위로 분담한다.

## 푸시 전 체크리스트

- [ ] 변경 파일 대상 `sh .githooks/pre-commit <변경 파일...>` 통과 (`--no-verify` 금지)
- [ ] 마크다운 변경 시 상대 링크 검사 통과 (pre-commit이 `check-links.sh`를 함께 실행)
- [ ] `.silent/`·`docs/agent/`·`docs/architecture/`·`docs/guides/`·`.agents/skills/`·`llms.txt` 변경 시 `python3 tools/gen-llms-txt/gen_llms_txt.py --check` 통과 (또는 `sh .githooks/check-llms-txt.sh`)
- [ ] 새 스킬은 frontmatter `name`(폴더 이름과 일치)·`description`·`metadata(author, origin)`를 넣고 `python3 tools/list-skills/list_skills.py --write`로 `.agents/skills/README.md`를 갱신
- [ ] `node --check`를 못 쓰는 환경에서 JS(`web/page_*.js` 등)를 고쳤으면 최상위 `const`/`let` 선행 참조(TDZ)와 `getElementById` 대상 id 누락을 정적 스캔으로 확인한다(TDZ 1건으로 스크립트 전체가 죽어 로딩 스피너·탭 이동이 함께 막힘)
- [ ] 커밋 작성자는 `silent <20176737+s1len7@users.noreply.github.com>`, AI 공동 작성자 줄 없음, 커밋 메시지는 영어

## CI 확인 타이밍

- 푸시 직후 같은 턴에서 `gh run list --limit 4`로 CI 4종(`static-checks`, `security`, `version-tag`, `pages build and deployment`) 상태를 1회 확인한다.
- `success`가 아니면 실패 로그를 보고 원인을 고쳐 다시 푸시한다. CI 확인 전에는 완료라고 보고하지 않는다.
