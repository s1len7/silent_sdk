#!/usr/bin/env bash
# Freebuff CLI 설치 (npm, freebuff)
# - 사용자 Node.js(~/.local/node, setup_nodejs가 설치)에 전역 설치하고 ~/.local/bin/freebuff로 링크
# - 로그인은 설정하지 않음 (첫 실행 전에 freebuff login으로 로그인)
# - 이미 설치돼 있으면 건너뜀
# - Node.js가 먼저 설치돼 있어야 함 (setup_nodejs)
# Docs: https://docs.freebuff.page/cli/
# - 텔레메트리: 프롬프트·사용 데이터·광고 신호를 수집하고 공식 opt-out 설정이 없어 끌 수 없음
set -euo pipefail
source "$(dirname "$0")/lib.sh"

PATH="$LOCAL_BIN:$PATH"

if command -v freebuff >/dev/null 2>&1; then
    skip_done "Freebuff CLI is already installed ($(command -v freebuff))"
fi

echo "Installing the Freebuff CLI (npm, latest)"
npm_global_install freebuff@latest freebuff
freebuff --version
echo "Freebuff CLI setup done: run 'freebuff login' once, then 'freebuff' in a project folder"
