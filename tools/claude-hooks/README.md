# claude-hooks

장비 셋업 스크립트가 설치하는 Claude Code PreToolUse 가드 훅 폴더다. 원래 `devices/_shared/hooks/`에 있던 것을 옮겼다.

| 파일 | 역할 |
| --- | --- |
| [claude-guard.py](claude-guard.py) | Claude Code PreToolUse 가드 — 위험한 셸 명령과 비밀값 파일 쓰기를 차단·질문하고, 입력을 읽지 못하면 차단(fail-closed)한다. `devices/desktop/scripts/setup-claude-settings.ps1`과 `devices/imac-27-2019/scripts/setup_claude_code.sh`가 `~/.claude/hooks/`에 설치한다 |
| [silent_log.py](silent_log.py) | 공용 Python 로그 라이브러리(`tools/silent-log/silent_log.py`) 복사본 — `claude-guard.py`가 import한다 |
