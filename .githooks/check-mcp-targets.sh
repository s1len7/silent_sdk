#!/bin/sh
# lib-agent-detect.ps1에 등록된 에이전트가 MCP 등록 대상 표(lib-mcp-register.ps1의
# Targets/Excluded 주석)에 없으면 막는다. 새 에이전트가 MCP 등록에서 조용히
# 빠지는 것을 방지한다.
# 통과 조건: 감지 표의 모든 에이전트 이름이 대상 표 주석에 등장.

DETECT="devices/desktop/scripts/lib-agent-detect.ps1"
TABLE="devices/desktop/scripts/lib-mcp-register.ps1"
fail=0
agents=$(sed -n "/AgentKnownPaths/,/^}/p" "$DETECT" | grep -o "'[a-z-]*'" | tr -d "'" | sort -u)
for agent in $agents; do
    if ! grep -q "\b$agent\b" "$TABLE"; then
        echo "mcp-targets: agent '$agent' is detected but missing from the MCP target table in $TABLE"
        fail=1
    fi
done
exit $fail
