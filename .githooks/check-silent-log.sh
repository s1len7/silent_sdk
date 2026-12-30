#!/bin/sh
# 셋업 스크립트(devices/*/scripts/setup[-_]*.{sh,ps1})가 공용 tools/silent-log
# (또는 간접 로드되는 lib.sh / lib.ps1)를 실제로 로드·호출하는지 검사한다.
# 또 tools/**/*.ps1 및 tools/**/*.py가 파일 로그를 직접 이어 붙이지 않는지 검사한다.
# 스테이징되거나 인자로 지정된 tools/**/*.py가 print()를 쓰면서 silent_log를 안 쓰면 막는다.
# 결과 출력·JSONL 기록 등 본래 목적인 경우는 같은 줄에 'silent-log-exception: 사유' 주석을 단다.
# 사용법:
#   check-silent-log.sh              전체 셋업/로그 직접 쓰기 + 스테이징된 Python print() 검사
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
    # Require actual sourcing/invocation or an explicit silent-log-exception comment (not a bare mention).
    if grep -qE '^[[:space:]]*(source|\.)[[:space:]]+.*(silent-log\.(sh|ps1)|lib\.(sh|ps1))|\bWrite-LogConsole\b|\blog_console\b|silent-log-exception:[[:space:]]*[^[:space:]]' "$f"; then
        continue
    fi
    echo "missing silent-log usage: $f (source tools/silent-log or lib.{sh,ps1}, or add silent-log-exception)"
    fail=1
done

# tools/**/*.ps1 파일 로그 직접 쓰기 검사 (silent-log 모듈 자체 제외)
if [ $# -gt 0 ]; then
    tool_ps=""
    for f in "$@"; do
        case "$f" in
            tools/silent-log/*) ;;
            tools/*.ps1)
                tool_ps="$tool_ps $f" ;;
        esac
    done
else
    tool_ps=$(git ls-files -- 'tools/*.ps1' 'tools/**/*.ps1' | grep -v '^tools/silent-log/' || true)
fi
for f in $tool_ps; do
    [ -f "$f" ] || continue
    hits=$(grep -niE '(AppendAllText|WriteAllText|StreamWriter|Add-Content|Set-Content|Out-File|Tee-Object)[^#]*(\$[A-Za-z_]*log[A-Za-z_]*|\.log)' "$f" | grep -vE '^[0-9]+:[[:space:]]*#' | grep -vE 'silent-log-exception:[[:space:]]*[^[:space:]]' || true)
    if [ -n "$hits" ]; then
        echo "direct log file write: $f (use Write-LogfmtFile from tools/silent-log)"
        echo "$hits"
        fail=1
    fi
done

# tools/**/*.py 파일 로그 직접 쓰기 검사 (silent-log 모듈 자체·테스트 제외)
if [ $# -gt 0 ]; then
    tool_py_all=""
    for f in "$@"; do
        case "$f" in
            tools/silent-log/*|*/tests/*|*/test_*.py) ;;
            tools/*.py)
                tool_py_all="$tool_py_all $f" ;;
        esac
    done
else
    tool_py_all=$(git ls-files -- 'tools/*.py' 'tools/**/*.py' | grep -vE '^(tools/silent-log/|.*/tests/|.*/test_.*\.py$|.*test_.*\.py$)' || true)
fi
for f in $tool_py_all; do
    [ -f "$f" ] || continue
    hits=$(grep -nE 'open\([^)]*(\.log|\.jsonl|log_path|log_file)[^)]*["'\''](a|w|a\+|w\+)["'\'']' "$f" | grep -vE '^[0-9]+:[[:space:]]*#' | grep -vE 'silent-log-exception:[[:space:]]*[^[:space:]]' || true)
    if [ -n "$hits" ]; then
        echo "direct python log file write: $f (use silent_log or add silent-log-exception comment)"
        echo "$hits"
        fail=1
    fi
done

# Python print() 상태 출력 검사: 인자가 있으면 해당 파일, 없으면 스테이징된 파일만 검사
if [ $# -gt 0 ]; then
    py_candidates="$*"
else
    py_candidates=$(git diff --cached --name-only --diff-filter=ACMR -- 'tools/*.py' 'tools/**/*.py' 2>/dev/null || true)
fi
for f in $py_candidates; do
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

exit "$fail"
