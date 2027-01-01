#!/usr/bin/env bash
# korean-humanizer 스킬 설치 (한국어 AI 글쓰기 흔적 제거 스킬)
# - npx skills로 NomaDamas/k-skill의 korean-humanizer를 프로젝트 범위(저장소 .agents/skills, 커밋 대상) 설치해 Claude Code와 OpenCode에서 /korean-humanizer로 사용
# - 이미 설치돼 있으면 건너뜀
# - Node.js가 먼저 설치돼 있어야 함 (setup_nodejs)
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

repo_root="$(cd "$(dirname "$0")/../../.." && pwd)"
skill_dir="$repo_root/.agents/skills/korean-humanizer"
skill_file="$skill_dir/SKILL.md"

if [[ -f "$skill_file" ]]; then
    skip_done "korean-humanizer skill is already installed ($skill_file)"
fi

# npx skills 설치 도구는 익명 사용 데이터를 기본으로 보냄. 끄고 실행함
export DISABLE_TELEMETRY=1
export DO_NOT_TRACK=1
# npx가 skills 패키지를 자동으로 받게 함
(cd "$repo_root" && PATH="$LOCAL_BIN:$PATH" npx --yes skills add NomaDamas/k-skill --skill korean-humanizer -a '*' -y)
if [[ ! -f "$skill_file" ]]; then
    log_console 'setup_korean_humanizer' "korean-humanizer skill is not installed after running npx skills" >&2
    exit 1
fi
log_console 'setup_korean_humanizer' "korean-humanizer skill installed: $skill_file"
echo "Use /korean-humanizer in Claude Code or OpenCode. Restart the agent if it was already running"
