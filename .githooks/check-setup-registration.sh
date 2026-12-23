#!/bin/sh
# 설치 스크립트만 추가되고 README와 전체 셋업 단계가 빠진 커밋을 막는다.
# 검사 대상: devices/<장비>/scripts/setup-*.ps1, setup-*.sh 신규 추가
# 같은 장비 README.md와 setup.ps1(또는 setup.sh)에 스크립트 이름이 있어야 한다.
fail=0
for f in $(git diff --cached --name-only --diff-filter=A -- 'devices/*/scripts/setup-*.ps1' 'devices/*/scripts/setup-*.sh'); do
    device=$(echo "$f" | cut -d/ -f2)
    name=$(basename "$f")
    readme="devices/$device/README.md"
    if ! git show ":$readme" 2>/dev/null | grep -q "$name"; then
        echo "setup module missing in README: $f not in $readme"
        fail=1
    fi
    found=0
    for entry in "devices/$device/setup.ps1" "devices/$device/setup.sh"; do
        if git show ":$entry" 2>/dev/null | grep -q "$name"; then found=1; fi
    done
    if [ "$found" -eq 0 ]; then
        echo "setup module missing in full setup: $f not in devices/$device/setup.*"
        fail=1
    fi
done
exit $fail
