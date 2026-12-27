#!/bin/sh
# 새 AI 에이전트 설치 스크립트가 추가됐는데 lib-agent-rules.ps1 등록이나
# 명시적 제외 사유가 빠진 커밋을 막는다.
# 검사 대상: devices/desktop/scripts/setup-*-cli.ps1, setup-*-agent.ps1 신규 추가
# 통과 조건: devices/desktop/scripts/lib-agent-rules.ps1 또는 아래 EXCLUDE_RE 목록에 포함.

RULES_LIB="devices/desktop/scripts/lib-agent-rules.ps1"
# 제외 사유가 확정된 스크립트 (파일명, 한 줄 사유는 바로 위 주석에 기재):
# - setup-bitwarden-cli.ps1 : 비밀번호 관리자 CLI (에이전트 아님)
# - setup-happy-cli.ps1     : Claude Code 폰 원격 제어 (Claude Code 규칙 상속)
# - setup-freebuff-cli.ps1  : 공식 전역 지침서 경로 미확인
# - setup-vaaya-cli.ps1     : 무료 LLM API 프록시 CLI (다른 에이전트 설정 미변경)
# - setup-muse-cli.ps1      : 비공식 muse.ai 클라이언트 (전역 지침서 경로 미확인)
# - setup-github-cli.ps1   : GitHub CLI (에이전트 아님)
EXCLUDE_LIST="setup-github-cli.ps1 setup-bitwarden-cli.ps1 setup-happy-cli.ps1 setup-freebuff-cli.ps1 setup-vaaya-cli.ps1 setup-muse-cli.ps1"

fail=0
for f in $(git diff --cached --name-only --diff-filter=A -- 'devices/desktop/scripts/setup-*-cli.ps1' 'devices/desktop/scripts/setup-*-agent.ps1'); do
    name=$(basename "$f")
    # 명시적 제외 목록에 있으면 통과
    skip=0
    for ex in $EXCLUDE_LIST; do
        if [ "$name" = "$ex" ]; then skip=1; break; fi
    done
    [ "$skip" -eq 1 ] && continue

    # 파일명에서 키 토큰 추출 (예: setup-codex-cli.ps1 -> codex)
    key=$(echo "$name" | sed -E 's/^setup-(.+)-(cli|agent)\.ps1$/\1/' | tr '[:upper:]' '[:lower:]')
    if ! grep -iq "$key" "$RULES_LIB" 2>/dev/null; then
        echo "agent rules registration missing: $f (add '$key' to $RULES_LIB or EXCLUDE_LIST with reason in .githooks/check-agent-registration.sh)"
        fail=1
    fi
done
exit $fail
