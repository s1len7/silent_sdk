#!/bin/sh
# PATH를 바꾸는 설치 모듈은 새 터미널 조건에서 명령이 잡히는지 스스로
# 검증해야 한다. SSH 세션에서 설치하면 환경 변수 변경 알림이 화면
# 세션에 닿지 않아, 등록만 하고 확인 없이 보고하면 사용자 화면에서
# 명령을 못 찾는 일이 생긴다 (2026-12-22 duckchat).
# 규칙: 사용자 PATH를 쓰는 setup-*.ps1은 Test-FreshCommandPath 검증을
# 포함해야 한다. 검증은 레지스트리의 Machine+User PATH로 새 프로세스를
# 띄워 명령이 잡히는지 확인하는 방식이다.
fail=0
for f in "$@"; do
    case "$f" in
        */scripts/setup-*.ps1) ;;
        *) continue ;;
    esac
    [ -f "$f" ] || continue
    if grep -q "SetEnvironmentVariable('Path'" "$f" || grep -q 'SetEnvironmentVariable("Path"' "$f"; then
        if ! grep -q 'lib-path-verify' "$f" || ! grep -q "Test-FreshCommandPath '" "$f"; then
            echo "setup module changes user PATH without fresh-terminal verification (lib-path-verify + Test-FreshCommandPath call): $f" >&2
            fail=1
        fi
    fi
done
exit $fail
