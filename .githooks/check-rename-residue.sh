#!/bin/sh
# 이름 변경 잔여 검사: 스테이징에서 삭제된 파일의 이름(확장자 제외)이
# 추적 파일 어디에도 남아 있으면 막는다. 파일명만 바꾸고 단계 이름·예약
# 작업명·폴더명·문서 참조를 남기는 실수를 차단한다.
# 예외: llms.txt(자동 생성)는 제외한다.
set -eu

fail=0
deleted=$(git diff --cached --diff-filter=D --name-only)
added=$(git diff --cached --diff-filter=A --name-only)
for f in $deleted; do
    base=$(basename "$f")
    # 같은 파일명으로 새 경로에 추가된 파일은 폴더 이동이라 이름 잔여가 아니다.
    # (작은 파일은 내용 변경이 겹치면 rename 유사도가 낮아 삭제+추가로 보인다.)
    moved=0
    for a in $added; do
        if [ "$(basename "$a")" = "$base" ]; then moved=1; break; fi
    done
    [ "$moved" -eq 1 ] && continue
    # 같은 파일명의 추적 파일이 다른 경로에 남아 있으면(중복 사본 삭제 등)
    # 이름 참조는 남은 파일을 가리키는 것이라 잔여가 아니다.
    remaining=$(git ls-files -- "*/$base" "$base" | grep -vx "$f" || true)
    [ -n "$remaining" ] && continue
    stem=${base%.*}
    [ ${#stem} -ge 4 ] || continue
    # 명령 문서를 같은 이름의 스킬로 통합한 경우는 이름 잔여가 아니다.
    if git ls-files -- ".agents/skills/$stem/SKILL.md" | grep -q .; then continue; fi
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
