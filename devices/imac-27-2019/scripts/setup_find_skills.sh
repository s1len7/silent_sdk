#!/usr/bin/env bash
# find-skills 스킬 설치 (skills.sh에서 설치할 스킬을 찾는 스킬)
# - npx skills로 vercel-labs/skills의 find-skills를 프로젝트 범위(저장소 .agents/skills, 커밋 대상) 설치해 에이전트가 skills.sh에서 스킬을 찾게 함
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
skill_dir="$repo_root/.agents/skills/find-skills"
skill_file="$skill_dir/SKILL.md"

if [[ -f "$skill_file" ]]; then
    skip_done "find-skills skill is already installed ($skill_file)"
fi

# npx skills 설치 도구는 익명 사용 데이터를 기본으로 보냄. 끄고 실행함
export DISABLE_TELEMETRY=1
export DO_NOT_TRACK=1
# npx가 skills 패키지를 자동으로 받게 함
(cd "$repo_root" && PATH="$LOCAL_BIN:$PATH" npx --yes skills add vercel-labs/skills --skill find-skills -a '*' -y)
if [[ ! -f "$skill_file" ]]; then
    log_console 'setup_find_skills' "find-skills skill is not installed after running npx skills" >&2
    exit 1
fi
log_console 'setup_find_skills' "find-skills skill installed: $skill_file"
echo "Ask an agent to find a skill for a task. Restart the agent if it was already running"
