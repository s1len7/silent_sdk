#!/bin/sh
# Block stale 2-team org keywords outside .agents/architecture/org-chart.md.
set -eu

bad=0
tmp_list=$(mktemp)
trap 'rm -f "$tmp_list"' EXIT
git ls-files -- 'docs/*.md' 'docs/**/*.md' '.agents/*.md' '.agents/**/*.md' 'AGENTS.md' > "$tmp_list" 2>/dev/null || true

while IFS= read -r f; do
    [ -z "$f" ] && continue
    [ "$f" = ".agents/architecture/org-chart.md" ] && continue
    [ -f "$f" ] || continue
    if grep -nE '상시 지원팀|로컬 실행팀' "$f" >/dev/null 2>&1; then
        echo "stale org chart term outside org-chart.md: $f" >&2
        grep -nE '상시 지원팀|로컬 실행팀' "$f" >&2
        bad=1
    fi
done < "$tmp_list"

exit "$bad"
