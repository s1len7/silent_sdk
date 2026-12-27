#!/usr/bin/env bash
# fluent-korean 한국어 지침을 이 장비의 모든 AI 에이전트에 적용 (tools/fluent-korean)
# - 최초 실행 때 설치된 에이전트에 기본 켜짐을 적용함
# - 이후 실행은 토글 스크립트가 기록한 on/off 선택을 존중해 건너뜀
#   (셋업 재실행이 꺼둔 에이전트를 다시 켜지 않음)
# - 이후 켜고 끄기: tools/fluent-korean/toggle-fluent-korean.sh on|off|status
# Docs: https://github.com/snflkd/fluent-korean
set -euo pipefail
source "$(dirname "$0")/lib.sh"

repo="$(cd "$(dirname "$0")/../../.." && pwd)"
toggle="$repo/tools/fluent-korean/toggle-fluent-korean.sh"
state_file="$repo/tools/fluent-korean/fluent-korean.state"

if [[ -f "$state_file" ]]; then
    skip_done "fluent-korean toggle state already recorded ($state_file). Use toggle-fluent-korean.sh to change it"
fi

bash "$toggle" on
