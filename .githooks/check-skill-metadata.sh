#!/bin/sh
# 모든 .agents/skills/*/SKILL.md에 metadata(author·origin)와 .agents/README.md 목차 등록이 있는지 검사한다.
set -eu

fail=0
readme=".agents/README.md"

for sk in .agents/skills/*/SKILL.md; do
    [ -f "$sk" ] || continue
    name=$(basename "$(dirname "$sk")")
    if ! awk '
        NR == 1 && $0 == "---" { infm = 1; next }
        infm && $0 == "---" { infm = 0; exit }
        infm && /^metadata:/ { has_meta = 1 }
        infm && /^  author:/ { has_author = 1 }
        infm && /^  origin:/ { has_origin = 1 }
        END { exit !(has_meta && has_author && has_origin) }
    ' "$sk"; then
        echo "missing metadata (author/origin): $sk"
        fail=1
    fi
    if [ -f "$readme" ] && ! grep -qF "(skills/$name/SKILL.md)" "$readme"; then
        echo "skill not listed in $readme: $name"
        fail=1
    fi
done

exit "$fail"
