#!/bin/sh
# Block stale 2-team org keywords outside .agents/architecture/org-chart.md.
# 파일마다 grep을 띄우지 않고 git ls-files 목록을 awk 한 번으로 읽는다
# (Windows Git Bash에서 프로세스 기동 비용이 커서).
set -eu

bad=0
if ! git ls-files -- 'docs/*.md' 'docs/**/*.md' '.agents/*.md' '.agents/**/*.md' 'AGENTS.md' 2>/dev/null |
LC_ALL=C awk '
    {
        f = $0
        if (f == "" || f == ".agents/architecture/org-chart.md") next
        flagged = 0
        n = 0
        while ((rc = (getline line < f)) > 0) {
            n++
            if (line ~ /상시 지원팀|로컬 실행팀/) {
                if (!flagged) {
                    print "stale org chart term outside org-chart.md: " f
                    flagged = 1
                }
                print n ":" line
                bad = 1
            }
        }
        close(f)
    }
    END { exit bad }
' >&2
then
    bad=1
fi

exit "$bad"
