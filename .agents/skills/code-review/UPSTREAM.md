# code-review upstream

- 원본 저장소: [mattpocock/skills](https://github.com/mattpocock/skills) (MIT, Copyright (c) 2026 Matt Pocock)
- 공식 사이트: [aihero.dev/skills](https://www.aihero.dev/skills) (원본 저장소 GitHub 홈페이지에 등록된 공식 사이트)
- 원본 경로: `skills/engineering/code-review/` (2개 파일)
- 커밋: `558baad362af1352fb24c7998d758ba15ed8d581` (2026-12-28 10:13:12 -0600, `main`, 릴리스 `v1.3.2`)
- 라이선스: MIT. 이 폴더의 [LICENSE](LICENSE)는 원본 루트 `LICENSE` 사본이다.
- 도입일: 2026-12-31. 원본 공식 플러그인 `mattpocock-skills` v1.3.2(`.claude-plugin/plugin.json`의 27개 스킬)에 포함된 스킬이다.

## 배치

- `upstream/`: 원본 `skills/engineering/code-review/`을 바이트 그대로 복사했다(수정 0건). 원문 표기(코드 샘플 등)를 그대로 두려고 `.githooks`가 `/upstream/` 경로를 검사에서 제외하는 규칙을 따른다.
- `SKILL.md`: 얇은 한글 진입점. frontmatter `metadata.source`와 `SKILL_DIR=upstream/` 안내만 담는다.
- `LICENSE`: 원본 라이선스 사본.

## 검토 결과 (2026-12-31, 커밋 558baad3 기준)

- 파일: `SKILL.md`, `agents/openai.yaml` 2개(코드·스크립트 없음).
- 셸 실행·네트워크·비밀값·프롬프트 인젝션·숨은 지시: 없음. `git diff`·`git log` 같은 읽기 전용 git 명령과 병렬 서브에이전트 프롬프트 지침만 있다.
- 외부 URL·하드코딩 경로: 없음. 원문은 이슈 트래커 설정(`/setup-matt-pocock-skills`)을 전제하지만 저장소 규칙으로 대체한다(아래 차이 참고).

## 원문과 silent_sdk 규칙의 차이(기록용)

- **본문 언어**: `docs/agent/README.md`는 새 스킬 본문을 한글로 쓰라고 하지만, 외부 스킬 원문은 고치지 않고 영어 그대로 둔다. 한글 진입점 `SKILL.md`만 이 폴더에 따로 둔다.
- **이슈 트래커 설정**: 원문은 `/setup-matt-pocock-skills`가 제공한 이슈 트래커 문서를 전제한다. 이 저장소에서는 진입점 `SKILL.md`의 메모대로 저장소 문서와 작업 brief를 spec/표준 출처로 쓴다.
- **서브에이전트**: 원문은 병렬 서브에이전트를 요구한다. 에이전트에 서브에이전트 도구가 없으면 두 축을 순서대로 리뷰해 같은 두 제목으로 보고한다.

## 갱신 방법

새 커밋으로 올릴 때: `upstream/`을 새 `skills/engineering/code-review/`으로 통째로 교체하고, 이 파일의 커밋 SHA·날짜와 `docs/agent/skills-lock.json`의 `source_commit`·`local_sha256`을 갱신한 뒤 `sh .githooks/pre-commit --all`을 돌린다. 원문과 다르게 고친 파일이 생기면 여기에 파일과 사유를 적는다.
