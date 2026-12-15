#!/usr/bin/env bash
# Hermes Agent 설치 (공식 설치 스크립트, hermesagent.com)
# - ~/.hermes에 설치하고 hermes 명령을 ~/.local/bin에 둠. sudo 없음
# - --non-interactive로 설정 마법사를 건너뛰고, --no-gateway-service로 로그인 백그라운드 서비스도 설치하지 않음
# - 모델·계정은 설정하지 않음 (첫 실행 때 hermes setup으로 모델 연결)
# - 이미 설치돼 있으면 건너뜀
# Docs: https://hermesagent.com
set -euo pipefail
source "$(dirname "$0")/lib.sh"

PATH="$LOCAL_BIN:$PATH"

if command -v hermes >/dev/null 2>&1; then
    skip_done "Hermes Agent is already installed ($(command -v hermes))"
fi

echo "Installing Hermes Agent (official installer, non-interactive)"
installer="$(mktemp)"
trap 'rm -f "$installer"' EXIT
curl -fsSL https://hermesagent.com/install.sh -o "$installer"
bash "$installer" --non-interactive --no-gateway-service

if ! command -v hermes >/dev/null 2>&1; then
    echo "hermes not found after install (expected in $LOCAL_BIN)" >&2
    exit 1
fi
hermes --version
echo "Hermes Agent setup done: run 'hermes setup' once to connect a model, then 'hermes' in a project folder"
echo "Update: hermes update"
