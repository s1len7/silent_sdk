#!/bin/sh
# 셋업 스크립트(devices/*/scripts/setup[-_]*.{sh,ps1})가 공용 tools/silent-log
# (또는 간접 로드되는 lib.sh)를 쓰는지 검사한다.
# 사용법:
#   check-silent-log.sh              추적 중인 셋업 스크립트 전체 검사
#   check-silent-log.sh <파일>...    지정한 파일만 검사
set -eu

if [ $# -gt 0 ]; then
    files=""
    for f in "$@"; do
        case "$f" in
            devices/*/scripts/setup-*.sh|devices/*/scripts/setup_*.sh|devices/*/scripts/setup-*.ps1|devices/*/scripts/setup_*.ps1)
                files="$files $f"
                ;;
        esac
    done
else
    files=$(git ls-files -- 'devices/*/scripts/setup-*.sh' 'devices/*/scripts/setup_*.sh' 'devices/*/scripts/setup-*.ps1' 'devices/*/scripts/setup_*.ps1')
fi

fail=0
for f in $files; do
    [ -f "$f" ] || continue
    if grep -qE 'silent-log|Write-LogConsole|log_console|source .*/lib\.sh|source "\$\(dirname "\$0"\)/lib\.sh"|\.\s+.*lib\.ps1' "$f"; then
        continue
    fi
    echo "missing silent-log usage: $f (use tools/silent-log or source lib.sh)"
    fail=1
done

exit "$fail"
