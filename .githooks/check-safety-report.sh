#!/bin/sh
# 안전 검사 차단 보고에 what(어떤 검사인지)와 why(왜 통과하지 못했는지)가
# 있는지 검사한다. 사유를 알 수 없다는 명시도 why로 인정한다.
# 사용법:
#   check-safety-report.sh <파일>...  지정한 파일 검사 (pre-commit, 보고 전 확인용)
#   check-safety-report.sh            표준 입력 검사
# 한계: 채팅 보고 자체는 이 스크립트로 막을 수 없다. 채팅은 지침서의
# 보내기 전 기계적 대조로, 파일 보고는 이 검사로 강제한다.

check_text() {
    # 인자: 표시 이름. 표준 입력으로 본문을 받는다.
    name=$1
    # 표 행은 목차·색인 항목이라 보고문이 아니다. 트리거 판정에서 제외한다.
    body=$(grep -v '^|' || true)
    # 안전 검사 차단 언급이 없으면 통과한다.
    case "$body" in
        *"안전 검사"*"차단"*|*"안전 검사"*"통과하지 못"*|*"안전검사"*"차단"*|*"안전 검사에 막"*)
            ;;
        *)
            return 0
            ;;
    esac
    fail=0
    # what: 어떤 안전 검사인지. "what" 표기나 검사 주체 명시가 있어야 한다.
    case "$body" in
        *"what"*|*"어떤 안전 검사"*|*"검사 주체"*)
            ;;
        *)
            echo "safety report missing what (which safety check): $name" >&2
            fail=1
            ;;
    esac
    # why: 왜 통과하지 못했는지, 또는 사유를 알 수 없다는 명시.
    case "$body" in
        *"why"*|*"사유를 알 수 없"*|*"사유 코드"*"제공되지 않"*|*"판정 근거가 제공되지 않"*)
            ;;
        *)
            echo "safety report missing why (reason, or explicit unknown): $name" >&2
            fail=1
            ;;
    esac
    return $fail
}

fail=0
if [ $# -eq 0 ]; then
    check_text "stdin" || fail=1
else
    # 트리거 문구가 없는 파일은 어차피 통과하므로, '안전'이 든 파일만 골라 검사한다.
    # 전체 .md를 파일마다 grep하면 Windows에서 수십 초가 걸린다.
    # shellcheck disable=SC2046
    set -- $(grep -l '안전' -- "$@" 2>/dev/null)
    for f in "$@"; do
        [ -f "$f" ] || continue
        grep -Iq . "$f" 2>/dev/null || continue
        check_text "$f" < "$f" || fail=1
    done
fi
exit $fail
