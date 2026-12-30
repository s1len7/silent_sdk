#!/bin/sh
# 무엇: tmp/ 밖의 실행 로그 파일(.jsonl, .log)이 커밋에 포함되면 차단한다.
# 왜: 실행 중 쌓이는 로그·감사 기록은 tmp/ 아래에 두는 규칙(AGENTS.md)을 자동 차단으로 고정한다.
# 예외: 예제·픽스처 데이터는 파일명에 example 또는 fixture를 넣어 제외한다.
set -eu
fail=0
files=$(git diff --cached --name-only --diff-filter=AM)
for f in $files; do
  case "$f" in
    tmp/*|*/tmp/*) continue ;;
    *example*|*fixture*) continue ;;
    *.jsonl|*.log)
      echo "runtime-log: $f is a runtime log outside tmp/ (move it under tmp/ or gitignore it)"
      fail=1
      ;;
  esac
done
exit $fail
