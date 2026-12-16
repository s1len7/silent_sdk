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
# 감지는 설정 폴더가 아니라 실행 파일 기준 (lib.sh agent_exe_path).
# 폴더만 있고 실행 파일이 없으면 등록이 빠진 것이므로 경고로 남김.
# agents는 공용 ~/.agents/skills 폴더 자체라 폴더 기준으로 둠.
registered=""
for pair in \
    "claude:claude:$HOME/.claude" \
    "codex:codex:$HOME/.codex" \
    "opencode:opencode:$HOME/.config/opencode" \
    "kilo:kilo:$HOME/.config/kilo" \
    "gemini:gemini:$HOME/.gemini" \
    "antigravity:agy:$HOME/.gemini/antigravity-cli" \
    "cursor:cursor:$HOME/.cursor" \
    "copilot:copilot:$HOME/.copilot" \
    "agents::$HOME/.agents"
do
    platform="${pair%%:*}"
    rest="${pair#*:}"
    exe="${rest%%:*}"
    dir="${rest#*:}"
    installed=0
    if [[ -n "$exe" ]]; then
        if agent_exe_path "$exe" >/dev/null 2>&1; then installed=1; fi
    elif [[ -d "$dir" ]]; then
        installed=1
    fi
    if (( installed )); then
        echo "Registering the graphify skill: $platform"
        graphify install --platform "$platform"
        registered="$registered $platform"
    elif [[ -n "$exe" && -d "$dir" ]]; then
        echo "Warning: graphify: $platform config exists ($dir) but the $exe command was not found, registration skipped" >&2
    else
        echo "graphify: $platform is not installed, registration skipped"
    fi
done
if [[ -z "$registered" ]]; then
    echo "No agent executable found. Run the agent steps first" >&2
    exit 1
fi
echo "graphify setup done (skill:$registered)"
echo "Update: uv tool upgrade graphifyy, then rerun this step to refresh the skill"
echo "Use: graphify update <project folder>, then open graphify-out/graph.html"
