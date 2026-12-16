#!/usr/bin/env bash
# Gemini CLI 설치 (npm, @google/gemini-cli)
# - 사용자 Node.js(~/.local/node, setup_nodejs가 설치)에 전역 설치하고 ~/.local/bin/gemini로 링크
# - 로그인·API 키는 설정하지 않음 (첫 실행에서 Google 계정으로 로그인)
# - 이미 설치돼 있으면 설치는 건너뛰고 규칙 블록만 검사·갱신함
# - Node.js가 먼저 설치돼 있어야 함 (setup_nodejs)
# Docs: https://github.com/google-gemini/gemini-cli
set -euo pipefail
source "$(dirname "$0")/lib.sh"
source "$(dirname "$0")/lib_agent_rules.sh"

PATH="$LOCAL_BIN:$PATH"

already_installed=0
if command -v gemini >/dev/null 2>&1; then
    already_installed=1
else
    echo "Installing the Gemini CLI (npm, latest)"
    npm_global_install @google/gemini-cli@latest gemini
    gemini --version
fi

# 텔레메트리: 익명 사용 통계가 기본 켜짐. ~/.gemini/settings.json의 privacy.usageStatisticsEnabled = false로 끔
json_set_values "$HOME/.gemini/settings.json" '{"privacy":{"usageStatisticsEnabled":false}}'
telemetry_changed=$json_config_changed

# 설치가 끝난 뒤에만 규칙을 적용함 (설치 실패 시 규칙 파일만 남지 않게)
rules_status=0
agent_rules_apply gemini || rules_status=$?
if (( rules_status != 0 )); then
    echo "Failed to apply the silent_sdk rules to Gemini CLI. See the message above" >&2
    exit 1
fi
if (( already_installed && agent_rules_changed == 0 && telemetry_changed == 0 )); then
    skip_done "Gemini CLI is already installed ($(command -v gemini)) and the rules are already applied"
fi
echo "Gemini CLI setup done: run 'gemini' in a new terminal"
