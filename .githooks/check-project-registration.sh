#!/bin/sh
# devices/<장비>/projects/<이름> 새 프로젝트 폴더가 스테이징되면,
# 해당 장비 README.md에 프로젝트 이름이 등록돼 있는지 검사한다.
# 등록이 없으면 커밋을 막는다.

fail=0
new_projects=$(git diff --cached --name-only --diff-filter=A \
    | awk -F/ '$1 == "devices" && $3 == "projects" && NF >= 5 { print $2 "/" $4 }' \
    | sort -u)

for p in $new_projects; do
    device=${p%%/*}
    name=${p##*/}
    readme="devices/$device/README.md"
    # 스테이징된 README 내용을 우선 보고, 없으면 작업 트리 파일을 본다.
    if git show ":$readme" 2>/dev/null | grep -q "$name"; then
        continue
    fi
    if [ -f "$readme" ] && grep -q "$name" "$readme"; then
        continue
    fi
    echo "project not registered in $readme: $name" >&2
    fail=1
done

exit $fail
