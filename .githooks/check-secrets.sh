#!/bin/sh
# 비밀값처럼 보이는 리터럴이 커밋에 들어가는 것을 막는다.
# 검사: token/key/secret/password 변수에 박힌 긴 리터럴, tailnet IP 대역 # secret-ok
# 의도된 예외는 같은 줄에 secret-ok 주석을 단다.
# 사용법: check-secrets.sh            스테이징된 추가 줄 검사
#         check-secrets.sh --all      추적 파일 전체 검사 (CI용)

if [ "$1" = "--all" ]; then
    # 파일마다 grep/sed를 띄우면 Windows에서 수십 초가 걸려, 텍스트 파일 목록을
    # 한 번에 받아 awk 한 번으로 전체를 검사한다.
    git grep -I -l -z -e . -- . | xargs -0 env LC_ALL=C awk '
        FNR == 1 { file = FILENAME }
        {
            line = $0
            if (line ~ /secret-ok/) next
            if (file ~ /\/upstream\//) next
            if (file ~ /\.example\./) next
            lower = tolower(line)
            hit = ""
            if (lower ~ /(token|api[_-]?key|secret|password|passwd)[a-z0-9_]*[[:space:]]*[:=][[:space:]]*["\047][A-Za-z0-9_.\/+=-]{20,}["\047]/) hit = "secret-like literal"
            if (line ~ /100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]+\.[0-9]+/) hit = "tailnet IP literal"
            if (hit != "") {
                printf "%s: %s (add secret-ok comment if intentional)\n", hit, file
                bad = 1
            }
        }
        END { exit bad }
    '
    exit $?
fi
git diff --cached -U0 --diff-filter=ACM | LC_ALL=C awk '
    /^\+\+\+ b\// { file = substr($0, 7); next }
    /^\+/ {
        line = substr($0, 2)
        if (line ~ /secret-ok/) next
        if (file ~ /\/upstream\//) next
        if (file ~ /\.example\./) next
        lower = tolower(line)
        hit = ""
        if (lower ~ /(token|api[_-]?key|secret|password|passwd)[a-z0-9_]*[[:space:]]*[:=][[:space:]]*["\047][A-Za-z0-9_.\/+=-]{20,}["\047]/) hit = "secret-like literal"
        if (line ~ /100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]+\.[0-9]+/) hit = "tailnet IP literal"
        if (hit != "") {
            printf "%s: %s (add secret-ok comment if intentional)\n", hit, file
            bad = 1
        }
    }
    END { exit bad }
'
