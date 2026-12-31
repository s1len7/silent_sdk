#!/bin/sh
# 이름 변경 잔여 검사: 스테이징에서 삭제된 파일의 이름(확장자 제외)이
# 추적 파일 어디에도 남아 있으면 막는다. 파일명만 바꾸고 단계 이름·예약
# 작업명·폴더명·문서 참조를 남기는 실수를 차단한다.
# 예외: llms.txt(자동 생성)는 제외한다.
set -eu

fail=0
deleted=$(git diff --cached --diff-filter=D --name-only)
for f in $deleted; do
    base=$(basename "$f")
    stem=${base%.*}
    [ ${#stem} -ge 4 ] || continue
    # SKILL.md는 스킬 규격의 고정 파일명이라 스킬 폴더를 통합·삭제해도 이름 잔여가 아니다.
    case "$stem" in README|index|main|test|__init__|setup|config|kakao|stop|restart-bridge|SKILL) continue ;; esac
    hits=$(git grep -l -F -- "$stem" -- . ':!llms.txt' || true)
    if [ -n "$hits" ]; then
        echo "rename residue: '$stem' (deleted $f) still referenced in:"
        echo "$hits"
        fail=1
    fi
done
exit "$fail"
