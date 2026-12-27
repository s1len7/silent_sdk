# claude-switch

`desktop`(Windows PowerShell)에서 `~/.claude` 설정(스킬·MCP·`CLAUDE.md`·기록)은 **1개만 공유**하면서, **`FreeLLMAPI` ↔ `Codyssey` ↔ `Aclide` ↔ Default(원본)** 세 모드를 전환합니다.

- `run-claude-*.bat` / 터미널 별칭(`claude-*`): 해당 실행 프로세스에만 환경변수를 넣어 실행(`claude-default`는 `settings.json` 게이트웨이 키 복구 후 실행).
- `set-claude-*.bat`: `~/silent_sdk/.claude/settings.json`의 `env`에 각 모드 값을 기록·제거(기존 파일은 `settings.json.bak-<시각>` 백업, `.claude/.gitignore`로 커밋 차단).
- 콘솔 출력은 `tools/silent-log/silent-log.ps1`의 `Write-LogConsole`(`YYYY-MM-DD HH:MM:SS.fff [silent_sdk][<module>] <msg>`)을 사용합니다.

## 파일 구성

| 파일 | 역할 |
| --- | --- |
| `claude-profiles.ps1` | 공용 프로필 전환·설정 기록 본체 (`Invoke-Claude*`, `Set-Claude*Setting`, `Restore-ClaudeDefaultSetting`) |
| `claude-freellmapi.ps1` | `OpenAgentRelay` 등 비대화형 `--print` 단발 호출용 FreeLLMAPI 래퍼 |
| `set-claude-freellmapi.bat` | `~/silent_sdk/.claude/settings.json`을 FreeLLMAPI 기준으로 변경 |
| `set-claude-codyssey.bat` | `~/silent_sdk/.claude/settings.json`을 Codyssey 기준으로 변경 |
| `set-claude-aclide.bat` | `~/silent_sdk/.claude/settings.json`을 Aclide 기준으로 변경 |
| `set-claude-default.bat` | `~/silent_sdk/.claude/settings.json`의 게이트웨이 `env` 키 제거 (원본 복구) |
| `run-claude-freellmapi.bat` | 프로세스 환경변수만 전환해 FreeLLMAPI 모드로 실행 |
| `run-claude-codyssey.bat` | 프로세스 환경변수만 전환해 Codyssey 모드로 실행 |
| `run-claude-aclide.bat` | 프로세스 환경변수만 전환해 Aclide 모드로 실행 |
| `run-claude-default.bat` | `~/silent_sdk/.claude/settings.json` 복구 후 원본 모드로 실행 |

## 터미널 사용법

PowerShell `$PROFILE`에 아래 한 줄을 추가합니다.

```powershell
. "C:\path\to\silent_sdk\tools\claude-switch\claude-profiles.ps1"
```

이후 터미널에서:

```powershell
claude-freellmapi   # FreeLLMAPI (ANTHROPIC_AUTH_TOKEN, CLAUDE_CODE_AUTO_MODE_SERVER=0)
claude-codyssey     # Codyssey (ANTHROPIC_API_KEY, claude-opus-4-8 / claude-haiku-4)
claude-aclide       # Aclide (ANTHROPIC_AUTH_TOKEN, model aclide)
claude-default      # ~/silent_sdk/.claude/settings.json 복구 후 원본 실행
```

## 환경변수 / 시크릿

- `FREELLMAPI_AUTH_TOKEN`: FreeLLMAPI 통합 키 (환경변수 → `bw-session` → 루트 `.env`)
- `FREELLMAPI_BASE_URL`: 환경변수 → 루트 `.env` (예: `http://silent-nas.local:3001`, `/v1` 제외). 없으면 오류로 멈춤
- `CODYSSEY_API_KEY`: Codyssey API 키 (환경변수 → `bw-session` → 루트 `.env` → `~/silent_sdk/.claude/settings.json` 또는 `~/.claude/settings.json` 폴백)
- `CODYSSEY_BASE_URL`: 기본 `https://copa.codyssey.kr`
- `ACLIDE_API_KEY`: Aclide API 키 (환경변수 → `bw-session`의 `FREELLMAPI_ACLIDE_API_KEY` → 루트 `.env`)
- `ACLIDE_BASE_URL`: 기본 `https://aclide.com` (모델 `aclide`, Anthropic Messages 엔드포인트)

## 주의

- `FreeLLMAPI`는 `ANTHROPIC_API_KEY`가 남아 있으면 기동을 거부하므로, `claude-freellmapi`가 실행 동안 해당 변수를 제거했다가 종료 후 복원합니다.
- `set-claude-default.bat`(`run-claude-default.bat`)는 `~/silent_sdk/.claude/settings.json`에서 `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `ANTHROPIC_SMALL_FAST_MODEL`, `CLAUDE_CODE_AUTO_MODE_SERVER`만 제거하고, 텔레메트리 끄기·권한·훅 등 나머지 설정은 유지합니다.
