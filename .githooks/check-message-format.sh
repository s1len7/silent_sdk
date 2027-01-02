#!/usr/bin/env sh
# 외부 발신 메시지 양식(tools/message-format/message_format.py) 자동 검사.
# `[Pickle] ` 발신 접두사 누락·금지 태그(@everyone·@here 등 방송 멘션)·
# 대괄호 없는 접두사 리터럴을 Python 소스에서 찾는다.
# 아직 이관하지 않은 tools/silent-hub/ 레거시와 테스트 파일은 검사기 안의
# allowlist로 제외하므로 기존 코드 때문에 실패하지 않는다.
# 사용법:
#   check-message-format.sh              스테이징된 파일 검사 (git hook)
#   check-message-format.sh --all        추적 중인 전체 파일 검사 (CI의 pre-commit --all)
#   check-message-format.sh <파일>...    지정한 파일 검사
#   check-message-format.sh --text "..." 외부 발신 메시지 한 건 검사
set -eu

# Windows Store 스텁은 존재 검사만 통과하고 실행하면 실패하므로,
# check-llms-txt.sh처럼 실제 실행 가능 여부로 고른다.
if python3 -c "pass" >/dev/null 2>&1; then
    PY=python3
elif py -3 -c "pass" >/dev/null 2>&1; then
    PY="py -3"
elif python -c "pass" >/dev/null 2>&1; then
    PY=python
else
    echo "check-message-format: python not found, skipping" >&2
    exit 0
fi

if [ ! -f tools/message-format/check_outbound_format.py ]; then
    exit 0
fi

$PY tools/message-format/check_outbound_format.py "$@"
