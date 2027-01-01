# diff-html

`git diff`를 GitHub 스타일 색상 HTML 파일 하나로 만든다. 코드 수정 뒤 폰으로 파일별 변경(`+` 초록, `-` 빨강)을 확인할 때 쓴다. 상시 서버는 없고, 필요할 때 명령 한 번으로 파일만 만든다.

- 엔진: [diff2html](https://github.com/rtfpessoa/diff2html) (MIT, npm `diff2html-cli`). 설치는 [setup-diff2html.ps1](../../devices/generic-windows/scripts/setup-diff2html.ps1) 모듈이 맡고, 없으면 `npx`로 임시 실행한다.
- 신규(untracked) 파일도 포함한다(gitignore된 파일은 제외). 인덱스를 건드리지 않는 `git diff --no-index` 방식이라 스테이징 상태가 바뀌지 않는다.
- 생성 HTML에는 폰 화면 폭에 맞추는 viewport 설정이 들어간다.

## 사용법

저장소 루트에서 실행한다.

```powershell
py -3 tools/diff-html/diff_html.py
```

```bash
python3 tools/diff-html/diff_html.py
```

- 기본 출력: `tmp/diff-html-<작업명>/diff-preview.html` (git 미추적, 작업별 `tmp/<작업명>/` 격리 규칙을 따름). `<작업명>`은 현재 브랜치 이름에서 `/`를 `-`로 바꾸고 40자로 줄인 뒤 짧은 해시를 붙인 값(분리 HEAD·커밋 없는 저장소는 짧은 커밋 해시 또는 `task`)이라 작업마다 폴더가 갈리고 다른 작업의 결과를 지우지 않는다. 출력 경로를 표준 출력으로 한 줄만 찍으므로 에이전트는 HTML 내용을 읽지 않고 첨부만 하면 된다.
- 변경이 없으면 `no changes`만 찍고 파일을 만들지 않는다.
- 옵션: `--repo <경로>`, `--base <기준>`(기본 `HEAD`, 스테이징 포함), `--output <파일>`, 뒤에 경로를 주면 그 경로만 담는다.
