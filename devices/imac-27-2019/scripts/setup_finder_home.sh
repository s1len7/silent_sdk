#!/usr/bin/env bash
# Finder의 새 윈도우 기본 위치를 홈 폴더(~)로 설정
# (Finder > 설정 > 일반 > "새로운 Finder 윈도우 보기"와 같은 값)
# 값을 바꾼 뒤 Finder를 다시 시작해 바로 적용함 (열려 있던 Finder 창은 닫힘)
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

target=PfHm
path="file://$HOME/"

if [[ "$(defaults read com.apple.finder NewWindowTarget 2>/dev/null || true)" == "$target" \
    && "$(defaults read com.apple.finder NewWindowTargetPath 2>/dev/null || true)" == "$path" ]]; then
    skip_done "New Finder windows already open in $HOME"
fi

defaults write com.apple.finder NewWindowTarget -string "$target"
defaults write com.apple.finder NewWindowTargetPath -string "$path"
killall Finder 2>/dev/null || true
log_console 'setup_finder_home' "New Finder windows open in $HOME (NewWindowTarget=$target, NewWindowTargetPath=$path)"
