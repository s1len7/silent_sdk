# 에이전트별 대화기록 저장 위치

- 경로는 홈 폴더 기준 상대 경로로 적는다. `~`와 `$HOME`은 같은 홈 폴더를 가리킨다.
- 2026-12-22에 Windows 장비에서 폴더와 파일 존재를 직접 확인한 것만 적었다. 확인하지 못한 것은 미확인으로 표시했다.

## 확인한 위치

| 에이전트 | 대화기록 위치 | 형식 |
| --- | --- | --- |
| Kilo Code | `~/.local/share/kilo/kilo.db` | SQLite. 세션, 메시지, 할 일 목록이 표로 들어 있다 |
| OpenCode | `~/.local/share/opencode/opencode.db` | SQLite |
| Hermes Agent | `$HOME/AppData/Local/hermes/state.db` | SQLite. 같은 폴더에 `state/`도 있다 |
| Cline CLI | `~/.cline/data/` | 폴더. `~/.cline/tasks/`도 있다 |
| Junie | `~/.junie/sessions/` | 폴더. 입력 기록은 `~/.junie/history.jsonl` |
| Claude Code | `~/.claude/sessions/` | 폴더 |
| Codex | `~/.codex/logs_2.sqlite`, `~/.codex/state_5.sqlite` | SQLite |
| Gemini CLI | `~/.gemini/history/`, `~/.gemini/tmp/` | 폴더 |
| Antigravity | `~/.muse/antigravity/` | 폴더 |
| Grok Build | `~/.grok/sessions/` | 폴더 |

## 주의

- Kilo Code의 VS Code 확장 폴더 `~/AppData/Roaming/Code/User/globalStorage/kilocode.kilo-code/`는 비어 있었다. 실제 기록은 위 `kilo.db`가 전부다.
- Cline VS Code 확장 폴더 `~/AppData/Roaming/Code/User/globalStorage/saoudrizwan.claude-dev/`는 없었다. CLI 기록만 있다.
- Qoder(`~/.qoder/`)와 Devin(`~/.config/devin/`)은 설정과 스킬 폴더만 있고 대화기록 위치는 미확인이다.
- Freebuff 대화기록 위치는 미확인이다.
- SQLite 파일은 에이전트가 돌고 있으면 `-wal`, `-shm` 파일이 함께 바뀐다. 복사해서 읽을 때는 세 파일을 같이 복사해야 최신 기록이 보인다.

## 관련 문서

- [agent-workspace-structure.md](agent-workspace-structure.md)
