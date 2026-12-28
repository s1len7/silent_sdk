# agent-sessions

에이전트별 세션 저장 위치를 찾아 세션 목록과 내용을 읽는 도구다. 읽기 전용으로 연다.

## 지원 에이전트

| 에이전트 | 세션 위치 | 형식 |
| --- | --- | --- |
| hermes | `%LOCALAPPDATA%\hermes\state.db` (Windows), `~/.hermes/state.db` (그 외) | SQLite `sessions`·`messages` 테이블 |

새 에이전트는 `agent_sessions.py`에 어댑터 클래스를 추가하고 `ADAPTERS`에 등록한다.

## 사용법

```powershell
py -3 tools\agent-sessions\agent_sessions.py hermes list --limit 20
py -3 tools\agent-sessions\agent_sessions.py hermes show <session-id> --limit 50
py -3 tools\agent-sessions\agent_sessions.py hermes list --json
```

## 테스트

```powershell
py -3 -m unittest discover -s tools\agent-sessions\tests
```
