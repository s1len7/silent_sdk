#!/usr/bin/env bash
# OpenCode v2 CLI 설치(공식 설치 스크립트) + 무료 기본 모델과 실패 시 대체 모델 설정
# - 설치: 공식 스크립트로 ~/.opencode/bin에 설치하고 ~/.local/bin/opencode로 링크
# - ~/.config/opencode/opencode.json: 기본 모델과 대체 플러그인 (다른 키는 그대로 둠)
# - ~/.config/opencode/opencode-fallback.json: 플러그인이 읽는 대체 모델 목록 (다른 키는 그대로 둠)
# - 무료 opencode/* 모델은 로그인이 필요 없음. 공용 장비이므로 API 키는 설정하지 않음
# - 모델 값은 generic-windows의 setup-opencode.ps1과 같게 맞춤
# - 잘못된 JSON 설정 파일은 덮어쓰지 않고 실패로 끝냄
# - 설치·기본 모델·대체 모델과 규칙 블록까지 모두 최신일 때만 SKIP
# Docs: https://opencode.ai/docs/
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
source "$(dirname "$0")/lib_agent_rules.sh"

config_dir="$HOME/.config/opencode"
config_file="$config_dir/opencode.json"
fallback_file="$config_dir/opencode-fallback.json"
model=opencode/deepseek-v4.1-flash-free
plugin=opencode-runtime-fallback@0.3.1
fallback_models='["opencode/mimo-v2.6-flash-free", "opencode/nemotron-3.5-super-vl-free"]'

# JSON 파일 내용 (없거나 비었으면 기본값), 잘못된 JSON이면 실패
# 사용법: read_json <파일> <기본값>
read_json() {
    if [[ -s "$1" ]]; then
        if ! jq -e 'if type == "object" then . else error("not an object") end' "$1"; then
            log_console 'setup_opencode' "Invalid JSON in $1, fix or remove it" >&2
            return 1
        fi
    else
        echo "$2"
    fi
}

# 임시 파일에 쓴 뒤 바꿔 넣음 (중간에 실패해도 기존 파일이 깨지지 않게)
write_json() {
    local tmp_file
    mkdir -p "$(dirname "$1")"
    tmp_file="$(mktemp "$1.XXXXXX")"
    jq . <<<"$2" > "$tmp_file"
    mv "$tmp_file" "$1"
}

PATH="$PATH:$LOCAL_BIN"
installed=0
# v2만 설치된 것으로 봄 (v1은 v2로 교체)
if [[ -x "$HOME/.opencode/bin/opencode" ]] && [[ "$("$HOME/.opencode/bin/opencode" --version 2>/dev/null)" == *v2.* ]]; then
    installed=1
fi

config="$(read_json "$config_file" '{"$schema": "https://opencode.ai/config.json"}')"
# 기본 모델을 덮어쓰고, 대체 플러그인이 없을 때만 추가 (어느 버전이든 있으면 그대로 둠)
new_config="$(jq --arg model "$model" --arg plugin "$plugin" '
    .model = $model
    | .plugins = (((.plugins // []) + (.plugin // [])) | map(select(test("^opencode-runtime-fallback(@|$)") | not)) + [$plugin])
    | del(.plugin)
' <<<"$config")"
fallback="$(read_json "$fallback_file" '{}')"
new_fallback="$(jq --argjson models "$fallback_models" '.fallback_models = $models' <<<"$fallback")"

config_done=0
[[ "$(jq -S . <<<"$config")" == "$(jq -S . <<<"$new_config")" && -s "$config_file" ]] && config_done=1
fallback_done=0
[[ "$(jq -S . <<<"$fallback")" == "$(jq -S . <<<"$new_fallback")" && -s "$fallback_file" ]] && fallback_done=1

already_done=0
if (( installed && config_done && fallback_done )); then
    already_done=1
fi

if (( ! installed )); then
    log_console 'setup_opencode' "Installing OpenCode v2 (official install script)"
    curl -fsSL --max-time 60 https://opencode.ai/v2/install | bash
    mkdir -p "$LOCAL_BIN"
    ln -sf "$HOME/.opencode/bin/opencode" "$LOCAL_BIN/opencode"
    "$HOME/.opencode/bin/opencode" --version
fi

if (( ! config_done )); then
    write_json "$config_file" "$new_config"
    log_console 'setup_opencode' "OpenCode default model set to $model with the $plugin plugin: $config_file"
fi
if (( ! fallback_done )); then
    write_json "$fallback_file" "$new_fallback"
    log_console 'setup_opencode' "OpenCode fallback models set to $(jq -r '.fallback_models | join(", ")' "$fallback_file"): $fallback_file"
fi
# 설치와 설정이 끝난 뒤에만 규칙을 적용함 (설치 실패 시 규칙 파일만 남지 않게)
rules_status=0
agent_rules_changed=0
agent_rules_apply opencode || rules_status=$?
if (( rules_status != 0 )); then
    log_console 'setup_opencode' "Failed to apply the silent_sdk rules to OpenCode. See the message above" >&2
    exit 1
fi
if (( already_done && agent_rules_changed == 0 )); then
    skip_done "OpenCode v2 is installed ($HOME/.opencode/bin/opencode) with the default model $model and the rules are already applied"
fi
log_console 'setup_opencode' "OpenCode setup done: run 'opencode' in a new terminal"
