#!/bin/sh
# 셋업 스크립트(devices/*/scripts/setup[-_]*.{sh,ps1})가 공용 tools/silent-log
# (또는 간접 로드되는 lib.sh / lib.ps1)를 실제로 로드·호출하는지 검사한다.
# 또 tools/**/*.ps1 및 tools/**/*.py가 파일 로그를 직접 이어 붙이지 않는지 검사한다.
# 스테이징되거나 인자로 지정된 tools/**/*.py가 print()를 쓰면서 silent_log를 안 쓰면 막는다.
# 스테이징된 추가 줄의 무음 예외 처리(bare `except:`, 본문이 `pass`뿐인 except, 빈 `catch {}`)와
# tools/ PowerShell·Bash가 silent-log 대신 Write-Host·echo로 콘솔 출력을 하는 경우를 막는다.
# 결과 출력·JSONL 기록 등 본래 목적인 경우는 같은 줄에 'silent-log-exception: 사유' 주석을 단다.
# 사용법:
#   check-silent-log.sh              스테이징된 파일 검사 (전체 검사는 CI의 --all)
#   check-silent-log.sh --all        추적 중인 전체 파일 검사 (CI의 pre-commit --all에서 호출).
#                                    기존 레거시 위반은 .github/static-checks/silent-log-baseline.txt와
#                                    비교해 제외하고, 베이스라인에 없는 새 위반만 차단한다.
#   check-silent-log.sh <파일>...    지정한 파일만 검사
# 검사는 파일당 프로세스를 띄우지 않고 파일 목록을 awk 한 번으로 읽어 처리한다
# (Windows Git Bash에서 grep/awk 프로세스 기동 비용이 커서).
set -eu

all=0
if [ "$#" -gt 0 ] && [ "$1" = "--all" ]; then
    all=1
    shift
fi

baseline_file=".github/static-checks/silent-log-baseline.txt"
tmpdir=$(mktemp -d)
trap 'rm -rf "$tmpdir"' EXIT
all_hits="$tmpdir/all_hits"
cand_list="$tmpdir/candidates"
diff_file="$tmpdir/staged.diff"
: > "$all_hits"

if [ "$#" -gt 0 ]; then
    mode=args
    printf '%s\n' "$@" > "$cand_list"
elif [ "$all" -eq 1 ]; then
    mode=all
    git ls-files > "$cand_list" || true
else
    mode=local
    git diff --cached --name-only --diff-filter=ACMR > "$cand_list" || true
fi

if [ "$mode" = "local" ]; then
    git diff --cached -U0 --diff-filter=ACMR -- 'tools/*' 'devices/*' > "$diff_file" || true
else
    : > "$diff_file"
fi

fail=0

# 1. 셋업 스크립트의 silent-log 로드·호출 검사.
LC_ALL=C awk -v list="$cand_list" '
    BEGIN {
        while ((getline f < list) > 0) {
            if (f == "") continue
            if (f !~ /^devices\/.*\/scripts\/setup[-_].*[.](sh|ps1)$/) continue
            rc = (getline line < f)
            if (rc < 0) continue
            found = 0
            if (rc > 0) {
                while (1) {
                    if (line ~ /^[[:space:]]*(source|[.])[[:space:]]+.*(silent-log[.](sh|ps1)|lib[.](sh|ps1))/) { found = 1; break }
                    if (line ~ /(^|[^A-Za-z0-9_\200-\377])Write-LogConsole([^A-Za-z0-9_\200-\377]|$)/) { found = 1; break }
                    if (line ~ /(^|[^A-Za-z0-9_\200-\377])log_console([^A-Za-z0-9_\200-\377]|$)/) { found = 1; break }
                    if (line ~ /silent-log-exception:[[:space:]]*[^[:space:]]/) { found = 1; break }
                    rc = (getline line < f)
                    if (rc <= 0) break
                }
            }
            close(f)
            if (!found) {
                print "missing silent-log usage: " f " (source tools/silent-log or lib.{sh,ps1}, or add silent-log-exception)"
                bad = 1
            }
        }
        exit bad
    }
' || fail=1

# 2. tools/**/*.ps1 파일 로그 직접 쓰기 검사 (silent-log 모듈 자체 제외).
LC_ALL=C awk -v list="$cand_list" '
    BEGIN {
        while ((getline f < list) > 0) {
            if (f == "") continue
            if (f !~ /^tools\// || f ~ /^tools\/silent-log\// || f !~ /[.]ps1$/) continue
            rc = (getline line < f)
            if (rc < 0) continue
            ln = 0
            started = 0
            while (rc > 0) {
                ln++
                low = tolower(line)
                if (low ~ /(appendalltext|writealltext|streamwriter|add-content|set-content|out-file|tee-object)[^#]*([$][a-z_]*log[a-z_]*|[.]log)/ && line !~ /^[[:space:]]*#/ && line !~ /silent-log-exception:[[:space:]]*[^[:space:]]/) {
                    if (!started) {
                        print "direct log file write: " f " (use Write-LogfmtFile from tools/silent-log)"
                        started = 1
                    }
                    print ln ":" line
                    bad = 1
                }
                rc = (getline line < f)
            }
            close(f)
        }
        exit bad
    }
' || fail=1

# 3. tools/**/*.py 파일 로그 직접 쓰기 검사 (silent-log 모듈 자체·테스트 제외).
LC_ALL=C awk -v list="$cand_list" -v mode="$mode" '
    BEGIN {
        q = "\047"
        dq = "\042"
        bs = "\\"
        cls = "[" dq bs q "]"
        re = "open[(][^)]*([.]log|[.]jsonl|log_path|log_file)[^)]*" cls "(a|w|a[+]|w[+])" cls
        while ((getline f < list) > 0) {
            if (f == "") continue
            if (f !~ /^tools\// || f !~ /[.]py$/) continue
            if (f ~ /^tools\/silent-log\// || f ~ /\/tests\// || f ~ /\/test_.*[.]py$/) continue
            if (mode == "all" && f ~ /test_.*[.]py$/) continue
            rc = (getline line < f)
            if (rc < 0) continue
            ln = 0
            started = 0
            while (rc > 0) {
                ln++
                if (line ~ re && line !~ /^[[:space:]]*#/ && line !~ /silent-log-exception:[[:space:]]*[^[:space:]]/) {
                    if (!started) {
                        print "direct python log file write: " f " (use silent_log or add silent-log-exception comment)"
                        started = 1
                    }
                    print ln ":" line
                    bad = 1
                }
                rc = (getline line < f)
            }
            close(f)
        }
        exit bad
    }
' || fail=1

# 4. Python print() 상태 출력 검사: 인자 → 지정 파일, --all → 추적 중인 전체, 없음 → 스테이징된 파일만.
LC_ALL=C awk -v list="$cand_list" -v all="$all" -v hits="$all_hits" '
    BEGIN {
        while ((getline f < list) > 0) {
            if (f == "") continue
            if (f ~ /^tools\/silent-log\// || f ~ /\/tests\// || f ~ /\/test_.*[.]py$/) continue
            if (f !~ /^tools\/.*[.]py$/) continue
            rc = (getline line < f)
            if (rc < 0) continue
            has_print = 0
            has_silent = 0
            has_exc = 0
            while (rc > 0) {
                if (line ~ /^[[:space:]]*print[(]/) has_print = 1
                if (index(line, "silent_log") > 0) has_silent = 1
                if (line ~ /silent-log-exception:[[:space:]]*[^[:space:]]/) has_exc = 1
                rc = (getline line < f)
            }
            close(f)
            if (has_print && !has_silent && !has_exc) {
                if (all == 1) {
                    print "print|" f >> hits
                } else {
                    print "print without silent-log: " f " (use silent_log from tools/silent-log, or add silent-log-exception comment)"
                    bad = 1
                }
            }
        }
        exit bad
    }
' || fail=1

# 5. 무음 예외 삼키기 검사: 인자 → 지정 파일 전체, --all → 추적 중인 전체 파일,
#    없음 → 스테이징된 추가 줄만 본다.
LC_ALL=C awk -v list="$cand_list" -v diff="$diff_file" -v mode="$mode" -v all="$all" -v hits="$all_hits" '
    function trim(s) {
        sub(/^[ \t\r]+/, "", s)
        sub(/[ \t\r]+$/, "", s)
        return s
    }
    function has_reason(s) { return s ~ /(#|\/\/)[ \t]*[^ \t\r]/ }
    function strip_comment(s, p) {
        if (p ~ /[.](js|jsx|ts|tsx|mjs)$/) sub(/\/\/.*/, "", s)
        else sub(/#.*/, "", s)
        return s
    }
    function check_file(f,   rc, line, n, ln, cur, nxt, body, next_body, nh, i, h, hit) {
        n = 0
        while ((rc = (getline line < f)) > 0) lines[++n] = line
        close(f)
        nh = 0
        for (ln = 1; ln <= n; ln++) {
            if (mode == "local" && !((f SUBSEP ln) in want)) continue
            cur = lines[ln]
            nxt = (ln < n) ? lines[ln + 1] : ""
            body = strip_comment(cur, f)
            next_body = strip_comment(nxt, f)
            if (f ~ /[.]py$/) {
                if (cur ~ /^[ \t]*except[ \t]*:/) {
                    if (!has_reason(cur)) hit[++nh] = "line " ln ": silent bare except: " trim(cur)
                    continue
                }
                if (cur ~ /^[ \t]*except([ \t(]|:)/) {
                    if (body ~ /:[ \t]*pass[ \t]*$/ || (body ~ /:[ \t]*$/ && trim(next_body) == "pass")) {
                        if (!has_reason(cur) && !has_reason(nxt)) hit[++nh] = "line " ln ": except with pass-only body: " trim(cur)
                    }
                }
            } else {
                if (body ~ /catch([ \t]*\[[^]]*\])?([ \t]*\([^)]*\))?[ \t]*\{[ \t]*\}/) {
                    if (!has_reason(cur)) hit[++nh] = "line " ln ": empty catch block: " trim(cur)
                    continue
                }
                if (body ~ /catch([ \t]*\[[^]]*\])?([ \t]*\([^)]*\))?[ \t]*\{[ \t]*$/ && trim(nxt) ~ /^\}/) {
                    if (!has_reason(cur) && !has_reason(nxt)) hit[++nh] = "line " ln ": empty catch block: " trim(cur)
                }
            }
        }
        if (nh > 0) {
            if (all == 1) {
                for (i = 1; i <= nh; i++) {
                    h = hit[i]
                    sub(/^line [0-9]*: /, "", h)
                    print "swallow|" f "|" h >> hits
                }
            } else {
                print "silent exception swallow: " f " (log the failure, or add a reason comment or silent-log-exception)"
                for (i = 1; i <= nh; i++) print hit[i]
                bad = 1
            }
        }
    }
    BEGIN {
        if (mode == "local") {
            curfile = ""
            while ((getline line < diff) > 0) {
                if (line ~ /^[+][+][+] b[/]/) {
                    curfile = substr(line, 7)
                } else if (line ~ /^@@ /) {
                    split(line, part, " ")
                    split(part[3], hunk, ",")
                    start = substr(hunk[1], 2) + 0
                    count = (hunk[2] == "" ? 1 : hunk[2] + 0)
                    if (curfile != "" && count > 0) {
                        for (i = 0; i < count; i++) want[curfile SUBSEP (start + i)] = 1
                        seen[curfile] = 1
                    }
                }
            }
            close(diff)
        }
        while ((getline f < list) > 0) {
            if (f == "") continue
            if (f ~ /^tools\/silent-log\// || f ~ /\/upstream\// || f ~ /\/tests\// || f ~ /\/test\// || f ~ /\/node_modules\//) continue
            if (f ~ /\/test_.*[.]py$/ || f ~ /_test[.]py$/ || f ~ /[.]test[.](ts|js|mjs)$/) continue
            if (!(f ~ /^tools\/.*[.](py|ps1|js|mjs|ts|jsx|tsx)$/ || f ~ /^devices\/.*[.](py|ps1|js|mjs|ts)$/)) continue
            if (mode == "local" && !(f in seen)) continue
            check_file(f)
        }
        exit bad
    }
' || fail=1

# 6. PowerShell·Bash 콘솔 출력 우회 검사: 인자 → 지정 파일, --all → 추적 중인 전체, 없음 → 스테이징된 파일만.
LC_ALL=C awk -v list="$cand_list" -v all="$all" -v hits="$all_hits" '
    BEGIN {
        while ((getline f < list) > 0) {
            if (f == "") continue
            if (f ~ /^tools\/silent-log\// || f ~ /\/upstream\// || f ~ /\/tests\// || f ~ /\/test\// || f ~ /\/test_/ || f ~ /[.]test[.]/) continue
            if (f !~ /^tools\/.*[.](ps1|sh)$/) continue
            rc = (getline line < f)
            if (rc < 0) continue
            is_ps1 = (f ~ /[.]ps1$/)
            has_out = 0
            has_ok = 0
            has_exc = 0
            while (rc > 0) {
                if (is_ps1) {
                    if (line ~ /^[[:space:]]*Write-Host([^A-Za-z0-9_\200-\377]|$)/) has_out = 1
                    if (line ~ /Write-LogConsole|Write-Logfmt|silent-log[.]ps1|silent_log/) has_ok = 1
                } else {
                    if (line ~ /^[[:space:]]*echo([[:space:]]|$)/) has_out = 1
                    if (line ~ /log_console|silent-log[.]sh|silent_log/) has_ok = 1
                }
                if (line ~ /silent-log-exception:[[:space:]]*[^[:space:]]/) has_exc = 1
                rc = (getline line < f)
            }
            close(f)
            if (has_out && !has_ok && !has_exc) {
                if (is_ps1) {
                    if (all == 1) {
                        print "console|write-host|" f >> hits
                    } else {
                        print "Write-Host without silent-log: " f " (use Write-LogConsole from tools/silent-log, or add silent-log-exception comment)"
                        bad = 1
                    }
                } else {
                    if (all == 1) {
                        print "console|echo|" f >> hits
                    } else {
                        print "echo without silent-log: " f " (use log_console from tools/silent-log, or add silent-log-exception comment)"
                        bad = 1
                    }
                }
            }
        }
        exit bad
    }
' || fail=1

# --all 모드: 파일 전체 검사에서 나온 위반을 베이스라인과 비교한다.
# 베이스라인에 있는 기존 레거시 위반은 통과시키고, 새 위반·개수 증가만 실패로 본다.
if [ "$all" -eq 1 ] && [ "$#" -eq 0 ]; then
    all_current="$tmpdir/all_current"
    all_expected="$tmpdir/all_expected"
    LC_ALL=C awk '
        { count[$0]++ }
        END {
            for (line in count) printf "%d|%s\n", count[line], line
        }
    ' "$all_hits" | LC_ALL=C sort > "$all_current"
    : > "$all_expected"
    if [ -f "$baseline_file" ]; then
        LC_ALL=C sort "$baseline_file" > "$all_expected"
    fi
    new_hits=$(comm -23 "$all_current" "$all_expected" || true)
    stale_hits=$(comm -13 "$all_current" "$all_expected" || true)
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
