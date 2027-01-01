#!/usr/bin/env bash
# graphify 설치 (PyPI graphifyy, uv tool)
# - uv가 없으면 공식 설치 스크립트로 ~/.local/bin에 설치 (sudo 없음)
# - uv tool로 graphifyy를 설치하고, graphify install로 감지된 에이전트 전체에 스킬 등록
# - 코드 추출은 로컬에서 하고 LLM·API 키가 필요 없음 (graphify update 기준)
# Docs: https://github.com/Graphify-Labs/graphify
# - 텔레메트리: 없음 (추적·분석 없음). 로컬 질의 로그(~/.cache/graphify-queries.log)는
#   GRAPHIFY_QUERY_LOG_DISABLE=1을 ~/.zshrc에 넣어 끔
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

PATH="$LOCAL_BIN:$PATH"

did_work=0
set_shell_env GRAPHIFY_QUERY_LOG_DISABLE 1
if (( shell_env_changed )); then did_work=1; fi

if ! command -v graphify >/dev/null 2>&1; then
    if ! command -v uv >/dev/null 2>&1; then
        log_console 'setup_graphify' "Installing uv (official installer, ~/.local/bin)"
        curl -LsSf --max-time 60 https://astral.sh/uv/install.sh | sh
        if ! command -v uv >/dev/null 2>&1; then
            log_console 'setup_graphify' "uv not found after install: $LOCAL_BIN/uv" >&2
            exit 1
        fi
    fi
    log_console 'setup_graphify' "Installing graphify (uv tool, PyPI graphifyy)"
    uv tool install --force graphifyy
    if ! command -v graphify >/dev/null 2>&1; then
        log_console 'setup_graphify' "graphify not found after install: $LOCAL_BIN/graphify" >&2
        exit 1
    fi
    did_work=1
fi

graphify --version
# 감지된 에이전트 전체에 스킬 등록. 다시 실행해도 안전함 (자기 스킬 파일만 덮어씀)
# 감지는 설정 폴더가 아니라 실행 파일 기준 (lib.sh agent_exe_path).
# 폴더만 있고 실행 파일이 없으면 등록이 빠진 것이므로 경고로 남김.
# agents는 공용 ~/.agents/skills 폴더 자체라 폴더 기준으로 둠.
# 스킬 파일 위치는 graphify 설치 코드(install.py _platform_skill_destination)의
# 사용자 범위 기본 경로다. 이미 스킬 파일이 있는 플랫폼은 다시 등록하지 않는다.
registered=""
for pair in \
    "claude:claude:$HOME/.claude:${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/graphify/SKILL.md" \
    "codex:codex:$HOME/.codex:$HOME/.codex/skills/graphify/SKILL.md" \
    "opencode:opencode:$HOME/.config/opencode:$HOME/.config/opencode/skills/graphify/SKILL.md" \
    "kilo:kilo:$HOME/.config/kilo:$HOME/.config/kilo/skills/graphify/SKILL.md" \
    "gemini:gemini:$HOME/.gemini:$HOME/.gemini/skills/graphify/SKILL.md" \
    "antigravity:agy:$HOME/.gemini/antigravity-cli:$HOME/.gemini/config/skills/graphify/SKILL.md" \
    "cursor:cursor:$HOME/.cursor:.cursor/rules/graphify.mdc" \
    "copilot:copilot:$HOME/.copilot:$HOME/.copilot/skills/graphify/SKILL.md" \
    "agents::$HOME/.agents:$HOME/.agents/skills/graphify/SKILL.md"
do
    platform="${pair%%:*}"
    rest="${pair#*:}"
    exe="${rest%%:*}"
    rest="${rest#*:}"
    dir="${rest%%:*}"
    skill="${rest#*:}"
    installed=0
    if [[ -n "$exe" ]]; then
        if agent_exe_path "$exe" >/dev/null 2>&1; then installed=1; fi
    elif [[ -d "$dir" ]]; then
        installed=1
    fi
    if (( installed )); then
        if [[ -f "$skill" ]]; then
            log_console 'setup_graphify' "graphify: $platform skill is already registered"
        else
            log_console 'setup_graphify' "Registering the graphify skill: $platform"
            graphify install --platform "$platform"
            did_work=1
        fi
        registered="$registered $platform"
    elif [[ -n "$exe" && -d "$dir" ]]; then
        log_console 'setup_graphify' "Warning: graphify: $platform config exists ($dir) but the $exe command was not found, registration skipped" >&2
    else
        log_console 'setup_graphify' "graphify: $platform is not installed, registration skipped"
    fi
done
if [[ -z "$registered" ]]; then
    log_console 'setup_graphify' "No agent executable found. Run the agent steps first" >&2
    exit 1
fi
if (( ! did_work )); then
    skip_done "graphify is already installed and registered"
fi
log_console 'setup_graphify' "graphify setup done (skill:$registered)"
echo "Update: uv tool upgrade graphifyy, then rerun this step to refresh the skill"
echo "Use: graphify update <project folder>, then open graphify-out/graph.html"
