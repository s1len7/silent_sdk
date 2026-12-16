#!/usr/bin/env bash
# korean-humanizer 스킬 설치 (한국어 AI 글쓰기 흔적 제거 스킬)
# - npx skills로 NomaDamas/k-skill의 korean-humanizer를 전역 설치해 Claude Code와 OpenCode에서 /korean-humanizer로 사용
# - 이미 설치돼 있으면 건너뜀
# - Node.js가 먼저 설치돼 있어야 함 (setup_nodejs)
set -euo pipefail
source "$(dirname "$0")/lib.sh"

skill_dir="$HOME/.agents/skills/korean-humanizer"
skill_file="$skill_dir/SKILL.md"

if [[ -f "$skill_file" ]]; then
    skip_done "korean-humanizer skill is already installed ($skill_file)"
fi

# npx skills 설치 도구는 익명 사용 데이터를 기본으로 보냄. 끄고 실행함
export DISABLE_TELEMETRY=1
export DO_NOT_TRACK=1
# npx가 skills 패키지를 자동으로 받게 함
PATH="$LOCAL_BIN:$PATH" npx --yes skills add NomaDamas/k-skill --skill korean-humanizer -g -a '*' -y
if [[ ! -f "$skill_file" ]]; then
    echo "korean-humanizer skill is not installed after running npx skills" >&2
    exit 1
fi
echo "korean-humanizer skill installed: $skill_file"
echo "Use /korean-humanizer in Claude Code or OpenCode. Restart the agent if it was already running"
