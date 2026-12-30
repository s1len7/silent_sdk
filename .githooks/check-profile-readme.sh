#!/bin/sh
# 무엇: 루트 README와 devices/generic-windows/README의 프로필 설명
#       (standard·complete 괄호 안 포함 항목)이 서로 같은지 대조한다.
# 왜: 같은 설명이 두 곳에 따로 적혀 있어 한쪽만 고치면 다른 쪽이
#     옛 설명으로 남는다 (standard에 VS Code가 들어간 뒤에도 루트
#     README는 Tailscale만 적혀 있었다).
# 예외: 없음. 설명을 바꿀 때는 두 파일을 함께 고친다.
set -eu

root_readme="README.md"
device_readme="devices/generic-windows/README.md"
bad=0

# 파일에서 "<프로필> (<설명>)" 첫 줄의 괄호 안 설명만 뽑는다.
extract() {
    grep -m 1 -E "$2 \([^)]*\)" "$1" | sed -E "s/.*$2 \(([^)]*)\).*/\1/" || true
}

for profile in standard complete; do
    root_desc=$(extract "$root_readme" "$profile")
    device_desc=$(extract "$device_readme" "$profile")
    if [ -z "$root_desc" ] || [ -z "$device_desc" ]; then
        echo "profile description missing: $profile (README.md='$root_desc', $device_readme='$device_desc')" >&2
        bad=1
    elif [ "$root_desc" != "$device_desc" ]; then
        echo "profile description mismatch: $profile" >&2
        echo "  README.md: $profile ($root_desc)" >&2
        echo "  $device_readme: $profile ($device_desc)" >&2
        bad=1
    fi
done

exit "$bad"
