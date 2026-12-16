#!/usr/bin/env bash
# graphify 설치 (PyPI graphifyy, uv tool)
# - uv가 없으면 공식 설치 스크립트로 ~/.local/bin에 설치 (sudo 없음)
# - uv tool로 graphifyy를 설치하고, graphify install로 감지된 에이전트 전체에 스킬 등록
# - 코드 추출은 로컬에서 하고 LLM·API 키가 필요 없음 (graphify update 기준)
# Docs: https://github.com/Graphify-Labs/graphify
# - 텔레메트리: 없음 (추적·분석 없음). 로컬 질의 로그(~/.cache/graphify-queries.log)는
#   GRAPHIFY_QUERY_LOG_DISABLE=1을 ~/.zshrc에 넣어 끔
set -euo pipefail
source "$(dirname "$0")/lib.sh"

PATH="$LOCAL_BIN:$PATH"

set_shell_env GRAPHIFY_QUERY_LOG_DISABLE 1

if ! command -v graphify >/dev/null 2>&1; then
    if ! command -v uv >/dev/null 2>&1; then
        echo "Installing uv (official installer, ~/.local/bin)"
        curl -LsSf https://astral.sh/uv/install.sh | sh
        if ! command -v uv >/dev/null 2>&1; then
            echo "uv not found after install: $LOCAL_BIN/uv" >&2
            exit 1
        fi
    fi
    echo "Installing graphify (uv tool, PyPI graphifyy)"
    uv tool install --force graphifyy
    if ! command -v graphify >/dev/null 2>&1; then
        echo "graphify not found after install: $LOCAL_BIN/graphify" >&2
        exit 1
    fi
fi

graphify --version
# 감지된 에이전트 전체에 스킬 등록. 다시 실행해도 안전함 (자기 스킬 파일만 덮어씀)
# 감지는 에이전트 단계가 만드는 설정 폴더 기준
registered=""
for pair in \
    "claude:$HOME/.claude" \
    "codex:$HOME/.codex" \
    "opencode:$HOME/.config/opencode" \
    "kilo:$HOME/.config/kilo" \
    "gemini:$HOME/.gemini" \
    "antigravity:$HOME/.gemini/antigravity" \
    "cursor:$HOME/.cursor" \
    "copilot:$HOME/.copilot" \
    "agents:$HOME/.agents"
do
    platform="${pair%%:*}"
    dir="${pair#*:}"
    if [[ -d "$dir" ]]; then
        echo "Registering the graphify skill: $platform"
        graphify install --platform "$platform"
        registered="$registered $platform"
    fi
done
if [[ -z "$registered" ]]; then
    echo "No agent config folder found. Run the agent steps first" >&2
    exit 1
fi
echo "graphify setup done (skill:$registered)"
echo "Update: uv tool upgrade graphifyy, then rerun this step to refresh the skill"
echo "Use: graphify update <project folder>, then open graphify-out/graph.html"
