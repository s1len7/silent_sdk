#!/usr/bin/env bash
# Kiro CLI 설치 (공식 설치 스크립트, cli.kiro.dev)
# - ~/.kiro에 설치하고 kiro-cli 명령을 ~/.local/bin에 둠. sudo 없음
# - 이미 설치돼 있으면 건너뜀
# - 규칙은 ~/.kiro/steering/AGENTS.md에 적용 (전역 지침서, 항상 포함됨)
# Docs: https://kiro.dev/docs/cli/setup.md, https://kiro.dev/docs/steering.md
set -euo pipefail
source "$(dirname "$0")/lib.sh"
source "$(dirname "$0")/lib_agent_rules.sh"

PATH="$LOCAL_BIN:$PATH"

already_installed=0
if command -v kiro-cli >/dev/null 2>&1; then
    already_installed=1
else
    echo "Installing Kiro CLI (official installer)"
    installer="$(mktemp "${TMPDIR:-/tmp}/kiro-install.XXXXXX")" || exit 1
    trap 'rm -f "$installer"' EXIT
    curl -fsSL https://cli.kiro.dev/install -o "$installer"
    bash "$installer"
fi

if ! command -v kiro-cli >/dev/null 2>&1; then
    echo "kiro-cli not found after install (expected in $LOCAL_BIN)" >&2
    exit 1
fi
kiro-cli --version

# 텔레메트리: 무료·개인 계정은 텔레메트리와 콘텐츠 공유가 기본 켜짐. 공식 설정 명령으로 둘 다 끔
telemetry_changed=0
for key in telemetry.enabled codeWhisperer.shareCodeWhispererContentWithAWS; do
    if [[ "$(kiro-cli settings "$key" 2>/dev/null || true)" != false* ]]; then
        kiro-cli settings "$key" false >/dev/null
        echo "Telemetry off: kiro-cli settings $key = false"
        telemetry_changed=1
    fi
done

# 설치가 끝난 뒤에만 규칙을 적용함 (설치 실패 시 규칙 파일만 남지 않게)
rules_status=0
agent_rules_apply kiro || rules_status=$?
if (( rules_status != 0 )); then
    echo "Failed to apply the silent_sdk rules to Kiro CLI. See the message above" >&2
    exit 1
fi
if (( already_installed && agent_rules_changed == 0 && telemetry_changed == 0 )); then
    skip_done "Kiro CLI is already installed ($(command -v kiro-cli)) and the rules are already applied"
fi
echo "Kiro CLI setup done: run 'kiro-cli' in a new terminal. Free tier: 50 credits/month"