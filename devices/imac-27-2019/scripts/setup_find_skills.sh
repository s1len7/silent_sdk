#!/usr/bin/env bash
# find-skills 스킬 설치 (skills.sh에서 설치할 스킬을 찾는 스킬)
# - npx skills로 vercel-labs/skills의 find-skills를 전역 설치해 에이전트가 skills.sh에서 스킬을 찾게 함
# - 이미 설치돼 있으면 건너뜀
# - Node.js가 먼저 설치돼 있어야 함 (setup_nodejs)
set -euo pipefail
source "$(dirname "$0")/lib.sh"

skill_dir="$HOME/.agents/skills/find-skills"
skill_file="$skill_dir/SKILL.md"

if [[ -f "$skill_file" ]]; then
    skip_done "find-skills skill is already installed ($skill_file)"
fi

# npx skills 설치 도구는 익명 사용 데이터를 기본으로 보냄. 끄고 실행함
export DISABLE_TELEMETRY=1
export DO_NOT_TRACK=1
# npx가 skills 패키지를 자동으로 받게 함
PATH="$LOCAL_BIN:$PATH" npx --yes skills add vercel-labs/skills --skill find-skills -g -a '*' -y
if [[ ! -f "$skill_file" ]]; then
    echo "find-skills skill is not installed after running npx skills" >&2
    exit 1
fi
echo "find-skills skill installed: $skill_file"
echo "Ask an agent to find a skill for a task. Restart the agent if it was already running"
