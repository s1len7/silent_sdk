#!/bin/sh
# CI(static-checks)의 ShellCheck 검사를 커밋 전에 같은 기준으로 돌린다.
# 사용법: check-shellcheck.sh <파일>...
# 기준선(.github/static-checks/shellcheck-baseline.txt)에 있는 기존 경고는 통과하고,
# 기준선에 없는 새 경고만 막는다. 2026-12-23 CI 실패(SC2034)가 커밋 전에
# 걸리지 않은 재발 방지책이다. .ps1의 PSScriptAnalyzer 검사와 같은 자리다.

if [ $# -eq 0 ]; then
    exit 0
fi

if ! command -v shellcheck >/dev/null 2>&1; then
    echo "shellcheck not found; cannot run ShellCheck check" >&2
    echo "install ShellCheck 0.12.0 (same as CI) and retry the commit" >&2
    exit 1
fi

baseline=.github/static-checks/shellcheck-baseline.txt
raw=$(mktemp)
current=$(mktemp)
base=$(mktemp)
trap 'rm -f "$raw" "$current" "$base"' EXIT

# CI와 같은 옵션·같은 정규화로 경고를 "파일|코드|메시지" 줄로 만든다.
shellcheck -S warning -x -P SCRIPTDIR --format=gcc --color=never "$@" > "$raw" || true
sed -E 's/^([^:]+):[0-9]+:[0-9]+: (error|warning|info|style): (.*) \[(SC[0-9]+)\]$/\1|\4|\3/' \
    "$raw" | LC_ALL=C sort > "$current"
LC_ALL=C sort "$baseline" > "$base"

new=$(comm -23 "$current" "$base")
if [ -n "$new" ]; then
    echo "New ShellCheck warnings not in the baseline:" >&2
    echo "$new" >&2
    exit 1
fi
exit 0
