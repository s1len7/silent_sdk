#!/bin/sh
# 새로 추가되는 디렉터리에 README.md가 없으면 커밋을 막는다.
# 제외: .github(GitHub이 루트 README.md보다 우선 표시), .agents/skills/<이름>(SKILL.md 사용), upstream/, tmp/, logs/, node_modules/

fail=0
new_dirs=$(git diff --cached --name-only --diff-filter=A | LC_ALL=C awk -F/ '
    NF >= 2 {
        dir = ""
        for (i = 1; i < NF; i++) {
            dir = (dir == "" ? $i : dir "/" $i)
            seen[dir] = 1
        }
    }
    END {
        for (d in seen) print d
    }
' | sort)

for d in $new_dirs; do
    # 예외 경로 건너뛰기
    case "$d" in
        .github) continue ;;
        */upstream|*/upstream/*|*/tmp|*/tmp/*|*/node_modules|*/node_modules/*|*/__pycache__|*/__pycache__/*) continue ;;
        .agents/skills/*) continue ;;
    esac
    # 이미 HEAD에 추적 중인 디렉터리는 "새 디렉터리"가 아니므로 건너뛴다.
    if git ls-tree -d HEAD "$d" 2>/dev/null | grep -q .; then
        continue
    fi
    # 스테이징 또는 HEAD에 README.md가 있는지 확인
    if git ls-files --cached -- "$d/README.md" | grep -q .; then
        continue
    fi
    echo "missing README.md in new directory: $d/" >&2
    fail=1
done

exit $fail
