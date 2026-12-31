#!/bin/sh
# 셋업 스크립트(devices/*/scripts/setup[-_]*.{sh,ps1})가 공용 tools/silent-log
# (또는 간접 로드되는 lib.sh / lib.ps1)를 실제로 로드·호출하는지 검사한다.
# 또 tools/**/*.ps1 및 tools/**/*.py가 파일 로그를 직접 이어 붙이지 않는지 검사한다.
# 스테이징되거나 인자로 지정된 tools/**/*.py가 print()를 쓰면서 silent_log를 안 쓰면 막는다.
# 스테이징된 추가 줄의 무음 예외 처리(bare `except:`, 본문이 `pass`뿐인 except, 빈 `catch {}`)와
# tools/ PowerShell·Bash가 silent-log 대신 Write-Host·echo로 콘솔 출력을 하는 경우를 막는다.
# 결과 출력·JSONL 기록 등 본래 목적인 경우는 같은 줄에 'silent-log-exception: 사유' 주석을 단다.
# 사용법:
#   check-silent-log.sh              전체 셋업/로그 직접 쓰기 + 스테이징된 파일 검사
#   check-silent-log.sh --all        추적 중인 전체 파일 검사 (CI의 pre-commit --all에서 호출).
#                                    기존 레거시 위반은 .github/static-checks/silent-log-baseline.txt와
#                                    비교해 제외하고, 베이스라인에 없는 새 위반만 차단한다.
#   check-silent-log.sh <파일>...    지정한 파일만 검사
set -eu

all=0
if [ "$#" -gt 0 ] && [ "$1" = "--all" ]; then
    all=1
    shift
fi

baseline_file=".github/static-checks/silent-log-baseline.txt"
all_hits=$(mktemp)
trap 'rm -f "$all_hits"' EXIT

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

# Python print() 상태 출력 검사: 인자가 있으면 해당 파일, --all이면 추적 중인 전체 파일, 없으면 스테이징된 파일만 검사
if [ $# -gt 0 ]; then
    py_candidates="$*"
elif [ "$all" -eq 1 ]; then
    py_candidates=$(git ls-files -- 'tools/*.py' 'tools/**/*.py' 2>/dev/null || true)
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
        if [ "$all" -eq 1 ]; then
            printf 'print|%s\n' "$f" >> "$all_hits"
        else
            echo "print without silent-log: $f (use silent_log from tools/silent-log, or add silent-log-exception comment)"
            fail=1
        fi
    fi
done

# 무음 예외 삼키기 검사: 인자가 있으면 해당 파일 전체, --all이면 추적 중인 전체 파일, 없으면 스테이징된 추가 줄만 본다.
if [ $# -gt 0 ]; then
    exc_candidates="$*"
elif [ "$all" -eq 1 ]; then
    exc_candidates=$(git ls-files -- 'tools/*' 'devices/*' 2>/dev/null || true)
else
    exc_candidates=$(git diff --cached --name-only --diff-filter=ACMR -- 'tools/*' 'devices/*' 2>/dev/null || true)
fi
for f in $exc_candidates; do
    case "$f" in
        tools/silent-log/*|*/upstream/*|*/tests/*|*/test/*|*/node_modules/*) continue ;;
        */test_*.py|*_test.py|*.test.ts|*.test.js|*.test.mjs) continue ;;
        tools/*.py|devices/*.py|tools/*.ps1|devices/*.ps1|tools/*.js|tools/*.mjs|tools/*.ts|tools/*.jsx|tools/*.tsx|devices/*.js|devices/*.mjs|devices/*.ts) ;;
        *) continue ;;
    esac
    [ -f "$f" ] || continue
    added=""
    if [ $# -eq 0 ] && [ "$all" -eq 0 ]; then
        added=$(git diff --cached -U0 -- "$f" | awk '
            /^@@ / {
                split($3, hunk, ",")
                start = substr(hunk[1], 2) + 0
                count = (hunk[2] == "" ? 1 : hunk[2] + 0)
                for (i = 0; i < count; i++) printf "%d ", start + i
            }
        ')
        [ -n "$added" ] || continue
    fi
    hits=$(LC_ALL=C awk -v nums="$added" -v path="$f" '
        function trim(s) { sub(/^[ \t\r]+/, "", s); sub(/[ \t\r]+$/, "", s); return s }
        function has_reason(s) { return s ~ /(#|\/\/)[ \t]*[^ \t\r]/ }
        function strip_comment(s) {
            if (path ~ /\.(js|jsx|ts|tsx|mjs)$/) sub(/\/\/.*/, "", s)
            else sub(/#.*/, "", s)
            return s
        }
        BEGIN {
            if (nums != "") {
                n = split(nums, list, " ")
                for (i = 1; i <= n; i++) want[list[i] + 0] = 1
            }
        }
        { lines[NR] = $0 }
        END {
            for (ln = 1; ln <= NR; ln++) {
                if (nums != "" && !(ln in want)) continue
                cur = lines[ln]
                nxt = (ln < NR) ? lines[ln + 1] : ""
                body = strip_comment(cur)
                next_body = strip_comment(nxt)
                if (path ~ /\.py$/) {
                    if (cur ~ /^[ \t]*except[ \t]*:/) {
                        if (!has_reason(cur)) printf "line %d: silent bare except: %s\n", ln, trim(cur)
                        continue
                    }
                    if (cur ~ /^[ \t]*except([ \t(]|:)/) {
                        if (body ~ /:[ \t]*pass[ \t]*$/ || (body ~ /:[ \t]*$/ && trim(next_body) == "pass")) {
                            if (!has_reason(cur) && !has_reason(nxt)) printf "line %d: except with pass-only body: %s\n", ln, trim(cur)
                        }
                    }
                } else {
                    if (body ~ /catch([ \t]*\[[^]]*\])?([ \t]*\([^)]*\))?[ \t]*\{[ \t]*\}/) {
                        if (!has_reason(cur)) printf "line %d: empty catch block: %s\n", ln, trim(cur)
                        continue
                    }
                    if (body ~ /catch([ \t]*\[[^]]*\])?([ \t]*\([^)]*\))?[ \t]*\{[ \t]*$/ && trim(nxt) ~ /^\}/) {
                        if (!has_reason(cur) && !has_reason(nxt)) printf "line %d: empty catch block: %s\n", ln, trim(cur)
                    }
                }
            }
        }
    ' "$f")
    if [ -n "$hits" ]; then
        if [ "$all" -eq 1 ]; then
            printf '%s\n' "$hits" | sed 's/^line [0-9]*: //' | while IFS= read -r hit; do
                printf 'swallow|%s|%s\n' "$f" "$hit" >> "$all_hits"
            done
        else
            echo "silent exception swallow: $f (log the failure, or add a reason comment or silent-log-exception)"
            echo "$hits"
            fail=1
        fi
    fi
done

# PowerShell·Bash 콘솔 출력 우회 검사: 인자가 있으면 해당 파일, --all이면 추적 중인 전체 파일, 없으면 스테이징된 파일만 검사
if [ $# -gt 0 ]; then
    console_candidates="$*"
elif [ "$all" -eq 1 ]; then
    console_candidates=$(git ls-files -- 'tools/*' 2>/dev/null || true)
else
    console_candidates=$(git diff --cached --name-only --diff-filter=ACMR -- 'tools/*' 2>/dev/null || true)
fi
for f in $console_candidates; do
    case "$f" in
        tools/silent-log/*|*/upstream/*|*/tests/*|*/test/*|*/test_*|*.test.*) continue ;;
        tools/*.ps1|tools/*.sh) ;;
        *) continue ;;
    esac
    [ -f "$f" ] || continue
    case "$f" in
        *.ps1)
            if grep -qE '^[[:space:]]*Write-Host\b' "$f" && ! grep -qE 'Write-LogConsole|Write-Logfmt|silent-log\.ps1|silent_log' "$f" && ! grep -qE 'silent-log-exception:[[:space:]]*[^[:space:]]' "$f"; then
                if [ "$all" -eq 1 ]; then
                    printf 'console|write-host|%s\n' "$f" >> "$all_hits"
                else
                    echo "Write-Host without silent-log: $f (use Write-LogConsole from tools/silent-log, or add silent-log-exception comment)"
                    fail=1
                fi
            fi
            ;;
        *.sh)
            if grep -qE '^[[:space:]]*echo([[:space:]]|$)' "$f" && ! grep -qE 'log_console|silent-log\.sh|silent_log' "$f" && ! grep -qE 'silent-log-exception:[[:space:]]*[^[:space:]]' "$f"; then
                if [ "$all" -eq 1 ]; then
                    printf 'console|echo|%s\n' "$f" >> "$all_hits"
                else
                    echo "echo without silent-log: $f (use log_console from tools/silent-log, or add silent-log-exception comment)"
                    fail=1
                fi
            fi
            ;;
    esac
done

# --all 모드: 파일 전체 검사에서 나온 위반을 베이스라인과 비교한다.
# 베이스라인에 있는 기존 레거시 위반은 통과시키고, 새 위반·개수 증가만 실패로 본다.
if [ "$all" -eq 1 ] && [ $# -eq 0 ]; then
    all_current=$(mktemp)
    all_expected=$(mktemp)
    LC_ALL=C sort "$all_hits" | uniq -c | awk '{ count = $1; $1 = ""; sub(/^ /, ""); print count "|" $0 }' | LC_ALL=C sort > "$all_current"
    : > "$all_expected"
    if [ -f "$baseline_file" ]; then
        LC_ALL=C sort "$baseline_file" > "$all_expected"
    fi
    new_hits=$(comm -23 "$all_current" "$all_expected" || true)
    stale_hits=$(comm -13 "$all_current" "$all_expected" || true)
    rm -f "$all_current" "$all_expected"
    if [ -n "$stale_hits" ]; then
        echo "notice: stale silent-log baseline entries (violations fixed; remove them from $baseline_file):"
        echo "$stale_hits"
    fi
    if [ -n "$new_hits" ]; then
        echo "silent-log violations not in baseline: fix them or add a reason comment / silent-log-exception (baseline: $baseline_file)"
        echo "$new_hits"
        fail=1
    fi
fi

exit "$fail"
