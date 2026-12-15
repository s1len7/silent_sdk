#!/usr/bin/env bash
# REA (Reverse Engineer Anything) 설치 (npm, rea-agents)
# - 사용자 Node.js(~/.local/node, setup_nodejs가 설치)에 전역 설치하고 ~/.local/bin/rea로 링크
# - rea setup으로 감지된 에이전트 전체에 MCP 서버와 번들 스킬을 등록
# - Hopper(네이티브 심층 분석)는 설치하지 않음 (JS/Electron·.NET 분석은 없이 동작)
# - Node.js가 먼저 설치돼 있어야 함 (setup_nodejs)
# Docs: https://github.com/morluto/rea
set -euo pipefail
source "$(dirname "$0")/lib.sh"

PATH="$LOCAL_BIN:$PATH"

if ! command -v rea >/dev/null 2>&1; then
    echo "Installing REA (npm, latest)"
    npm_global_install rea-agents@latest rea
fi

rea --version
# 감지된 에이전트 전체에 MCP 서버와 스킬 등록. 다시 실행해도 안전함 (기존 설정 백업)
rea setup --yes --all-detected
echo "REA setup done: restart the agents to load the REA MCP server"
