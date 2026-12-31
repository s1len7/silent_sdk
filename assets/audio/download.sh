#!/bin/sh
# incompetech 공개 배경음악(CC BY 4.0)을 공식 사이트에서 내려받는다.
# 사용법: ./download.sh [--force]
#   --force  이미 받은 파일도 다시 내려받는다.
# 이미 받은 파일은 건너뛰고, 임시 파일에 받은 뒤 성공했을 때만 제자리로 옮긴다.
set -eu

usage() {
    echo "usage: $0 [--force]"
}

force=0
for arg in "$@"; do
    case "$arg" in
        --force) force=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $arg" >&2; usage >&2; exit 2 ;;
    esac
done

script_dir="$(cd "$(dirname "$0")" && pwd)"
tmp=''
cleanup() {
    if [ -n "$tmp" ]; then
        rm -f -- "$tmp"
    fi
}
trap cleanup EXIT HUP INT TERM

fail=0
# 파일명|원본 URL (URL 안의 공백은 %20으로 인코딩한 형태 그대로 둔다)
while IFS='|' read -r name url; do
    if [ -z "$name" ]; then
        continue
    fi
    dest="$script_dir/$name"
    if [ -f "$dest" ] && [ "$force" -eq 0 ]; then
        echo "skip (already exists): $name"
        continue
    fi
    tmp="$dest.part.$$"
    echo "download: $name"
    if curl -fsSL --retry 2 -o "$tmp" "$url"; then
        mv -f -- "$tmp" "$dest"
        tmp=''
        echo "saved: $name"
    else
        rm -f -- "$tmp"
        tmp=''
        echo "failed: $name ($url)" >&2
        fail=1
    fi
done <<'EOF'
kevin-macleod-carefree.mp3|https://incompetech.com/music/royalty-free/mp3-royaltyfree/Carefree.mp3
kevin-macleod-monkeys-spinning-monkeys.mp3|https://incompetech.com/music/royalty-free/mp3-royaltyfree/Monkeys%20Spinning%20Monkeys.mp3
EOF

exit "$fail"
