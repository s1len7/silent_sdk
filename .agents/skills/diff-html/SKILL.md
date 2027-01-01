---
name: diff-html
description: 현재 변경을 폰용 색상 diff HTML로 만들어 첨부한다 (`/diff-html`).
metadata:
  author: silent
  origin: custom
---

# `/diff-html`

현재 저장소의 변경(신규 파일 포함)을 색상 diff HTML로 만든다. 절차 정본은 [tools/diff-html](../../../tools/diff-html/README.md)이다.

1. 저장소 루트에서 실행한다. Windows는 `py -3 tools/diff-html/diff_html.py`, 그 밖은 `python3 tools/diff-html/diff_html.py`이다.
2. 출력된 HTML 파일 경로를 보고에 첨부한다. HTML 내용은 읽지 않는다.
3. `no changes`가 나오면 첨부 없이 변경 없음으로 보고한다.
