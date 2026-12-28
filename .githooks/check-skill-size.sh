#!/bin/sh
# SKILL.md 파일이 너무 길어져 토큰 비용이 커지는 것을 경고(warn)로 알린다.
# 커밋은 차단하지 않는다.
# 사용법: check-skill-size.sh [최대 줄 수] (기본 100)

max_lines=${1:-100}
for f in $(git diff --cached --name-only --diff-filter=ACM -- '.agents/skills/*/SKILL.md'); do
    [ -f "$f" ] || continue
    lines=$(wc -l < "$f" | tr -d ' ')
    if [ "$lines" -gt "$max_lines" ]; then
        echo "warn: $f has $lines lines (limit $max_lines; consider slimming or splitting details)" >&2
    fi
done
exit 0
