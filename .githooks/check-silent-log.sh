#!/bin/sh
# 셋업 스크립트(devices/*/scripts/setup[-_]*.{sh,ps1})가 공용 tools/silent-log
# (또는 간접 로드되는 lib.sh)를 쓰는지 검사한다.
# 또 tools/**/*.ps1이 파일 로그를 직접 이어 붙이지 않는지 검사한다.
# 변경된 tools/**/*.py가 상태 출력을 print로 찍으면서 silent_log를 안 쓰면 막는다.
# 결과 출력이 본래 목적인 CLI는 'silent-log-exception: 사유' 주석으로 예외를 단다.
# 파일 로그는 silent-log 모듈(Write-LogfmtFile)로만 쓴다. 예외는 같은 줄에
# 'silent-log-exception: 사유' 주석을 단다.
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

# tools/**/*.ps1 파일 로그 직접 쓰기 검사 (silent-log 모듈 자체 제외)
if [ $# -gt 0 ]; then
    tool_files=""
    for f in "$@"; do
        case "$f" in
            tools/silent-log/*) ;;
            tools/*.ps1)
                tool_files="$tool_files $f" ;;
        esac
    done
else
    tool_files=$(git ls-files -- 'tools/*.ps1' 'tools/**/*.ps1' | grep -v '^tools/silent-log/' || true)
fi
for f in $tool_files; do
    [ -f "$f" ] || continue
    hits=$(grep -niE '(AppendAllText|WriteAllText|StreamWriter|Add-Content|Set-Content|Out-File|Tee-Object)[^#]*(\$[A-Za-z_]*log[A-Za-z_]*|\.log)' "$f" | grep -vE '^[0-9]+:[[:space:]]*#' | grep -vE 'silent-log-exception:[[:space:]]*[^[:space:]]' || true)
    if [ -n "$hits" ]; then
        echo "direct log file write: $f (use Write-LogfmtFile from tools/silent-log)"
        echo "$hits"
        fail=1
    fi
done

# 변경된 tools/**/*.py 상태 출력 검사 (파일 인자가 있을 때만, 기존 파일 소급 적용 안 함)
if [ $# -gt 0 ]; then
    for f in "$@"; do
        case "$f" in
            tools/silent-log/*|*/tests/*|*/test_*.py) continue ;;
            tools/*.py) ;;
            *) continue ;;
        esac
        [ -f "$f" ] || continue
        if grep -qE '^[[:space:]]*print\(' "$f" && ! grep -q 'silent_log' "$f" && ! grep -qE 'silent-log-exception:[[:space:]]*[^[:space:]]' "$f"; then
            echo "print without silent-log: $f (use silent_log from tools/silent-log, or add silent-log-exception comment)"
            fail=1
        fi
    done
fi

exit "$fail"
