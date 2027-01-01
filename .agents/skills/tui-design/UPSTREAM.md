# tui-design upstream

- 원본 저장소: [diegomarino/tui-design](https://github.com/diegomarino/tui-design) (GitHub이 공식 저장소, MIT). 별도 공식 사이트는 없고 원본이 만든 갤러리는 <https://diegomarino.github.io/tui-design/>이다.
- 원본 경로: `skills/tui-design/` (183개 파일, 2.6 MB)
- 커밋: `bc81639c83fb01feb74429454e4ad50706b7bb86` (2026-10-08 22:38:47 +0200, `main`, 릴리스 태그 없음)
- 라이선스: MIT (Copyright (c) 2026 @diegomarino). 이 폴더의 [LICENSE](LICENSE)는 원본 루트 `LICENSE`와 같은 내용이고, `upstream/LICENSE`에도 원본 그대로 들어 있다.
- 도입일: 2026-12-31. 도입 당시 저장소 상태: archived=false, 스타 28, 최근 push 2026-10-08.

## 배치

- `upstream/`: 원본 `skills/tui-design/`을 바이트 그대로 복사했다(수정 0건). 원문 표기(코드 샘플의 `??` 연산자 등)를 그대로 두려고 `.githooks`가 `/upstream/` 경로를 검사에서 제외하는 규칙을 따른다.
- `SKILL.md`: 얇은 진입점(한국어). frontmatter `metadata.source`와 `SKILL_DIR=upstream/` 안내만 담는다.
- `LICENSE`: 원본 라이선스 사본.

## 검토 결과 (2026-12-31, 커밋 bc81639c 기준)

`SKILL.md`, `references/*.md`, `scripts/*`, `assets/proto-starters/*`, 테마 JSON 전체를 grep과 열람으로 점검했다.

- 프롬프트 인젝션·은폐 지시·원격 스크립트 실행·비밀값 요청: 발견 없음.
- 네트워크: `scripts/check_versions.py --online`만 고정된 https 레지스트리 5곳(npm, PyPI, crates.io, api.github.com, proxy.golang.org)에 접속한다. 환경변수 `GITHUB_TOKEN`은 api.github.com 요청에만 Bearer로 붙고 다른 곳으로 보내지 않는다.
- 서브프로세스: `fc-match`, `rsvg-convert`, `pngquant`, 비공개 소켓 `tmux -L <이름>`(기본 서버를 죽이지 않음), `sys.executable`·`uv`로 같은 폴더 스크립트 실행. 사용자 입력을 셸 문자열로 넘기는 호출 없음.
- 파일 쓰기: 모두 사용자가 인자(`-o` 등)로 지정한 출력 경로에만 쓴다. 홈 디렉터리·rc 파일을 바꾸지 않는다(`~/.zshrc` 등은 문서 예시에만 나옴).
- 절대경로: 배포판 감지용 `/etc/os-release` 읽기 1건 외 없음. 비밀값 리터럴 없음.
- 의존성: proto-starters는 Ink 7·React 19·Textual 8.2.8·Bubble Tea v2·Ratatui 0.30·gum(v2)을 쓰고 코드를 벤더링하지 않는다. 설치는 사용자가 할 때만 한다.
- 바이너리 자산: `assets/test-card/*.png` 2장(테스트 카드 기준 이미지)뿐이다.

## 원문과 silent_sdk 규칙의 차이(기록용)

- **본문 언어**: `docs/agent/README.md`는 새 스킬 본문을 한글로 쓰라고 하지만, 외부 스킬 원문은 고치지 않고 영어 그대로 둔다. 한글 진입점 `SKILL.md`만 이 폴더에 따로 둔다.
- **색상 헥스값**: 원문은 `references/themes/*.json`의 hex를 토큰 해석용 데이터로 쓰지만 저장소 규칙은 mock에 원시 색을 쓰지 말라고 한다. 원문의 `render_mockup.py --check`가 mock에서 hex 직접 사용을 막으므로 실사용 충돌은 없다.
- **테마 라이선스**: 원본 `CREDITS.md` 기준으로 테마 색 값 출처는 대부분 MIT, Tokyo Night는 Apache-2.0 저장소의 MIT 헤더 파일, Dracula Alucard·Gruvbox는 원 저장소에 LICENSE 파일이 없어 원본이 "unclear"로 적어 두었다(색 값만 사용). 각 테마 JSON에 `license`·`sources` 필드가 들어 있다.
- **환경 도구**: `uv`·`rsvg-convert`·`tmux`·`fc-match`가 없으면 PNG 렌더·캡처 단계는 실행할 수 없다(원문 스크립트가 설치 안내를 출력하고 중단).

## 갱신 방법

새 커밋으로 올릴 때: `upstream/`을 새 `skills/tui-design/`으로 통째로 교체하고, 이 파일의 커밋 SHA·날짜와 `docs/agent/skills-lock.json`의 `source_commit`·`local_sha256`을 갱신한 뒤 `sh .githooks/pre-commit --all`을 돌린다. 원문과 다르게 고친 파일이 생기면 여기에 파일과 사유를 적는다.
