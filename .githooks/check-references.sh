#!/bin/sh
# 참조가 가리키는 파일·폴더가 실제로 있는지 검사한다.
# 폴더 이름을 바꾸고 참조를 안 고치면 커밋을 막는다.
# 사용법: check-references.sh [저장소 루트]  (생략하면 현재 폴더)
#
# 검사 대상:
#   1. tools/background-tray/tray-config.json의 "source" 폴더
#   2. 추적 파일 안에 적힌 tools/... , devices/... 경로 중
#      확장자가 있거나 /로 끝나는 것 (자리표시자 <...>와 * 포함은 제외)

root=${1:-.}
cd "$root" || exit 1
fail=0
checked=0

config="tools/background-tray/tray-config.json"
if [ -f "$config" ]; then
    sources=$(grep -oE '"source"[[:space:]]*:[[:space:]]*"[^"]+"' "$config" |
        sed -E 's/.*"source"[[:space:]]*:[[:space:]]*"//; s/"$//' | sort -u)
    for src in $sources; do
        checked=$((checked + 1))
        if [ ! -e "$src" ]; then
            echo "reference: tray source not found: $src" >&2
            fail=1
        fi
    done
fi

refs_file=$(mktemp)
git ls-files -- '*.md' '*.ps1' '*.psm1' '*.sh' '*.json' '*.py' '*.mjs' '*.bat' '*.cmd' |
    grep -v '^tmp/' |
    tr '\n' '\0' |
    xargs -0 grep -HoE '(tools|devices)/[A-Za-z0-9_./-]+' 2>/dev/null |
    sed 's/:/ /' |
    sort -u > "$refs_file"

while IFS=' ' read -r file ref; do
    case "$ref" in
        */) continue ;;
        *.*) path=$ref ;;
        *) continue ;;
    esac
    path=${path%.}
    case "$path" in
        *'<'*|*'*'*|*'...'*) continue ;;
        */.env|*/config.json) continue ;;
        # gitignore된 런타임 상태 파일 (tools/ 내부 표준 경로)
        tools/*/queue.json|tools/*/*.lock|tools/*/*.dpapi|tools/*/*.state|tools/*/state/*) continue ;;
        devices/*.md) continue ;;
    esac
    # 문서 예시용 가짜 경로는 제외한다.
    case "$path" in
        tools/example*|devices/example*) continue ;;
    esac
    checked=$((checked + 1))
    if [ ! -e "$path" ]; then
        # .gitignore로 의도적으로 추적 제외한 런타임 파일은 오탐에서 제외한다.
        git check-ignore -q -- "$path" 2>/dev/null && continue
        echo "reference: $file points to missing path: $path" >&2
        fail=1
    fi
done < "$refs_file"
rm -f "$refs_file"

# MinGit 버전 단일 원본과 각 setup의 핀 fallback이 어긋나면 막는다.
mingit_ver=$(cat devices/_shared/mingit-version.txt 2>/dev/null)
if [ -n "$mingit_ver" ]; then
    for f in devices/desktop/setup.ps1 devices/generic-windows/setup.ps1 devices/generic-windows/setup.cmd devices/thinkpad-s2-2g/setup.ps1 devices/titan-s260/setup.ps1; do
        if ! grep -q "$mingit_ver" "$f"; then
            echo "reference: MinGit version mismatch in $f (expected $mingit_ver)" >&2
            fail=1
        fi
    done
fi

if [ "$checked" -eq 0 ]; then
    echo "reference: nothing checked (config or tracked files missing)" >&2
    exit 1
fi
exit $fail
