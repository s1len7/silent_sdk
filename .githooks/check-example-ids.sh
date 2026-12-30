#!/bin/sh
# 무엇: *.example.* 파일에 17자리 이상 숫자 ID가 있으면 차단한다.
# 왜: 공개 예시에는 플레이스홀더만 넣는 규칙(AGENTS.md)을 자동 차단으로 고정한다.
# 예외: 없음. 실제 ID는 로컬 실설정에만 둔다.
set -eu
fail=0
for f in $(git diff --cached --name-only --diff-filter=AM); do
  case "$f" in
    *.example.*)
      if git show ":$f" | grep -qE '[0-9]{17,}'; then
        echo "example-ids: $f contains a long numeric ID (use a placeholder)"
        fail=1
      fi
      ;;
  esac
done
exit $fail
