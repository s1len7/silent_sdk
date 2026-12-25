# claude-switch

`desktop`(Windows PowerShell)에서 `~/.claude` 설정(스킬·MCP·`CLAUDE.md`·기록)은 **1개만 공유**하면서, 실행 시 프로세스 환경변수만 갈아 끼워 **`FreeLLMAPI` ↔ `Codyssey` ↔ 원본** 세 모드를 충돌 없이 전환합니다.

## 사용법

PowerShell `$PROFILE`에 아래 한 줄을 추가합니다.

```powershell
. "C:\path\to\silent_sdk\tools\claude-switch\claude-profiles.ps1"
```

이후 터미널에서:

```powershell
claude-free        # FreeLLMAPI (ANTHROPIC_AUTH_TOKEN, CLAUDE_CODE_AUTO_MODE_SERVER=0)
claude-codyssey    # Codyssey (ANTHROPIC_API_KEY, claude-opus-4-8 / claude-haiku-4)
claude-default     # 원본 복구 후 실행 (settings.json env 게이트웨이 키 제거)
```

탐색기에서 더블클릭할 때는 목적에 따라 아래 배치 파일을 씁니다.

| 모드 | 설정만 변경 (`~/silent_sdk/.claude/settings.json`) | 프로세스 실행 (환경변수 전환) |
| --- | --- | --- |
| FreeLLMAPI | `set-claude-freellmapi.bat` | `run-claude-freellmapi.bat` |
| Codyssey | `set-claude-codyssey.bat` | `run-claude-codyssey.bat` |
| Default (원본) | `set-claude-default.bat` | `run-claude-default.bat` |

- `set-claude-*.bat`는 기존 파일이 있으면 `settings.json.bak-<시각>`으로 백업하고 `env` 키만 교체·제거합니다(`.claude/.gitignore`로 커밋 차단).
- `run-claude-*.bat`는 `settings.json`을 덮어쓰지 않고 해당 실행 프로세스에만 환경변수를 넣어 실행합니다(`run-claude-default.bat`는 복구 후 실행).

## 환경변수 / 시크릿

- `FREELLMAPI_AUTH_TOKEN`: FreeLLMAPI 통합 키 (환경변수 → `bw-session` → 루트 `.env`)
- `FREELLMAPI_BASE_URL`: 환경변수 → 루트 `.env` (예: `http://silent-nas.local:3001`, `/v1` 제외). 없으면 오류로 멈춤
- `CODYSSEY_API_KEY`: Codyssey API 키 (환경변수 → `bw-session` → 루트 `.env` → 기존 `~/.claude/settings.json` 폴백)
- `CODYSSEY_BASE_URL`: 기본 `https://copa.codyssey.kr`

## 주의

- `FreeLLMAPI`는 `ANTHROPIC_API_KEY`가 남아 있으면 기동을 거부하므로, `claude-free`가 실행 동안 해당 변수를 제거했다가 종료 후 복원합니다.
- 기존 `settings.json`의 `env` 블록에 URL·키가 남아 있으면 지워 두는 것이 가장 안전합니다. `claude-default`(`run-claude-default.bat`)가 백업(`settings.json.bak-<시각>`)을 남기고 `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `ANTHROPIC_SMALL_FAST_MODEL`, `CLAUDE_CODE_AUTO_MODE_SERVER`를 지워 원본으로 복구합니다. 텔레메트리 끄기 등 나머지 설정은 유지합니다.
