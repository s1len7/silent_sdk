# 에이전트 서브에이전트 정의

Claude Code 전용 서브에이전트 정의 파일(`*.md`)을 두는 폴더다. `devices/desktop/scripts/lib-agent-rules.ps1`이 `.claude/agents` 정션을 이 폴더로 연결한다.

| 파일 | 역할 |
| --- | --- |
| [docs-reviewer.md](docs-reviewer.md) | `silent_sdk` 문서 구조·깨진 상대 링크·중복·시각화 누락을 읽기 전용으로 점검하는 서브에이전트 |

- 에이전트별 전용 지침은 [../rules/agents/README.md](../rules/agents/README.md)에 두며 이 폴더와 섞지 않는다.
