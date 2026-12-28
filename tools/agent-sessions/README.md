# agent-sessions

에이전트별 세션 저장 위치를 찾아 세션 목록과 내용을 읽는 도구다. 읽기 전용으로 연다.

## 지원 에이전트

| 에이전트 | 세션 위치 | 형식 |
| --- | --- | --- |
| hermes | `%LOCALAPPDATA%\hermes\state.db` (Windows), `~/.hermes/state.db` (그 외) | SQLite `sessions`·`messages` 테이블 |
| claude | `~/.claude/projects/<프로젝트>/<세션>.jsonl` | JSONL |
| codex | `~/.codex/state_*.sqlite`, `~/.codex/sessions/**/*.jsonl` | SQLite 스레드 + rollout JSONL |
| gemini | `~/.gemini/tmp/<프로젝트>/chats/*.jsonl` | JSONL |
| copilot | `~/.copilot/session-store.db` | SQLite `sessions`·`turns` 테이블 |
| opencode | `~/.local/share/opencode/opencode.db` | SQLite `session`·`message`·`part` 테이블 |
| kilo | `~/.local/share/kilo/kilo.db` | SQLite (opencode 형식) |
| kilocode | `~/.local/share/kilocode/kilo.db`, 없으면 `~/.local/share/kilo/kilo.db` | SQLite (opencode 형식) |
| cline | `~/.cline/data/db/sessions.db`, `~/.cline/data/sessions/<세션>/*.messages.json` | SQLite + JSON |
| junie | `~/.junie/sessions/<세션>/summary.json`, `checkpoints/*.json`, `events.jsonl` | JSON + JSONL |

새 에이전트는 `agent_sessions.py`에 어댑터 클래스를 추가하고 `ADAPTERS`에 등록한다.
어댑터는 SQLite를 `mode=ro`로 열고 JSON·체크포인트는 읽기만 하며, 세션 내용에 섞인
토큰·비밀번호·API 키는 `***`로 가려서 출력한다. junie 목록의 메시지 수는 `tasks.json`
항목 수이므로 실제 대화 메시지 수와 다를 수 있다.

## 사용법

```powershell
py -3 tools\agent-sessions\agent_sessions.py hermes list --limit 20
py -3 tools\agent-sessions\agent_sessions.py hermes show <session-id> --limit 50
py -3 tools\agent-sessions\agent_sessions.py hermes list --json
```

`<에이전트>` 자리에 `claude`, `codex`, `gemini`, `copilot`, `opencode`, `kilo`,
`kilocode`, `cline`, `junie`를 넣을 수 있다. 각 에이전트의 실제 세션으로 목록·내용 조회를
검증했고, 저장 위치가 없으면 `FileNotFoundError`를 낸다.

## 테스트

```powershell
py -3 -m unittest discover -s tools\agent-sessions\tests
```
