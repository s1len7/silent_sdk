# wizard upstream

- 원본 저장소: [mattpocock/skills](https://github.com/mattpocock/skills) (MIT, Copyright (c) 2026 Matt Pocock)
- 공식 사이트: [aihero.dev/skills](https://www.aihero.dev/skills) (원본 저장소 GitHub 홈페이지에 등록된 공식 사이트)
- 원본 경로: `skills/engineering/wizard/` (3개 파일)
- 커밋: `558baad362af1352fb24c7998d758ba15ed8d581` (2026-12-28 10:13:12 -0600, `main`, 릴리스 `v1.3.2`)
- 라이선스: MIT. 이 폴더의 [LICENSE](LICENSE)는 원본 루트 `LICENSE` 사본이다.
- 도입일: 2026-12-31. 원본 공식 플러그인 `mattpocock-skills` v1.3.2(`.claude-plugin/plugin.json`의 27개 스킬)에 포함된 스킬이다.

## 배치

- `upstream/`: 원본 `skills/engineering/wizard/`을 바이트 그대로 복사했다(수정 0건). 원문 표기(코드 샘플 등)를 그대로 두려고 `.githooks`가 `/upstream/` 경로를 검사에서 제외하는 규칙을 따른다.
- `SKILL.md`: 얇은 한글 진입점. frontmatter `metadata.source`와 `SKILL_DIR=upstream/` 안내만 담는다.
- `LICENSE`: 원본 라이선스 사본.

## 검토 결과 (2026-12-31, 커밋 558baad3 기준)

- 파일: `SKILL.md`, `template.sh`, `agents/openai.yaml` 3개.
- `template.sh` 점검: 사람 입력을 읽어 `.env`에 쓰고, `gh secret set`·`gh variable set`로 GitHub Actions 비밀값·변수에 기록하며, OS 기본 명령(`start`/`xdg-open`/`open`)으로 URL을 연다. 네트워크 요청·원격 스크립트 실행·`eval`·`curl | sh` 없음. `STRIPE_SECRET_KEY`는 예시 변수 이름과 입력 안내일 뿐 실제 비밀값 리터럴이 아니다.
- `SKILL.md`: 마법사 작성 절차 산문. 프롬프트 인젝션·숨은 지시 없음.

## 원문과 silent_sdk 규칙의 차이(기록용)

- **본문 언어**: `docs/agent/README.md`는 새 스킬 본문을 한글로 쓰라고 하지만, 외부 스킬 원문은 고치지 않고 영어 그대로 둔다. 한글 진입점 `SKILL.md`만 이 폴더에 따로 둔다.
- **플랫폼**: 원문은 bash·`gh`를 전제한다. 이 저장소 desktop 장비는 PowerShell 셋업 모듈을 쓰고, bash 마법사는 범용 장비·WSL에서만 쓴다.
- **비밀값**: 원문은 `gh secret set`과 `.env` 기록을 기본으로 하지만, 이 저장소 규칙상 비밀값은 Vaultwarden 우선이고 `.env`는 공개 저장소에 커밋하지 않는다.

## 갱신 방법

새 커밋으로 올릴 때: `upstream/`을 새 `skills/engineering/wizard/`으로 통째로 교체하고, 이 파일의 커밋 SHA·날짜와 `docs/agent/skills-lock.json`의 `source_commit`·`local_sha256`을 갱신한 뒤 `sh .githooks/pre-commit --all`을 돌린다. 원문과 다르게 고친 파일이 생기면 여기에 파일과 사유를 적는다.
