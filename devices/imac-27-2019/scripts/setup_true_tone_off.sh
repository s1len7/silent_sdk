#!/usr/bin/env bash
# True Tone을 꺼서 주변광에 따른 색온도 자동 보정을 끔
# macOS가 공개하지 않은 CoreBrightness의 CBTrueToneClient를 쓰며 관리자 권한은 필요 없음
# True Tone은 사용자별 설정이라 이 스크립트를 실행한 사용자에게만 적용됨
set -euo pipefail
# silent-log 공통 로그(log_console). 못 찾으면 기존 echo와 같은 출력으로 폴백해 셋업이 멈추지 않음
if ! declare -F log_console >/dev/null 2>&1; then
    _silent_log_src="${BASH_SOURCE[0]:-}"
    if [[ -n "$_silent_log_src" && -f "$(dirname "$_silent_log_src")/../../../tools/silent-log/silent-log.sh" ]]; then
        # shellcheck disable=SC1091
        source "$(dirname "$_silent_log_src")/../../../tools/silent-log/silent-log.sh" 2>/dev/null || true
    fi
    if ! declare -F log_console >/dev/null 2>&1; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
    unset _silent_log_src
fi

source "$(dirname "$0")/lib.sh"

set +e
result="$(
    osascript -l JavaScript <<'JS'
ObjC.import('Foundation');
$.NSBundle.bundleWithPath('/System/Library/PrivateFrameworks/CoreBrightness.framework').load;
var cls = $.NSClassFromString('CBTrueToneClient');
if (!cls) {
    'unsupported';
} else {
    var client = cls.alloc.init;
    if (!client.supported || !client.available) {
        'unsupported';
    } else if (!client.enabled) {
        'already';
    } else {
        client.setEnabled(false);
        client.enabled ? 'failed' : 'off';
    }
}
JS
)"
status=$?
set -e

if [[ $status -ne 0 ]]; then
    log_console 'setup_true_tone_off' "Failed to control True Tone" >&2
    exit 1
fi

case "$result" in
    off) log_console 'setup_true_tone_off' "True Tone turned off" ;;
    already) skip_done "True Tone is already off" ;;
    unsupported) skip_done "True Tone is not supported on this display" ;;
    *) log_console 'setup_true_tone_off' "Failed to turn off True Tone (result: $result)" >&2; exit 1 ;;
esac
