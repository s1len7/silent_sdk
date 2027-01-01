# reverse-api-engineer

API 없는 웹사이트를 브라우저로 탐색하며 뒤의 요청을 기록하고, 타입 있는 API 클라이언트 코드를 만들어 동작까지 확인하는 도구([kalil0321/reverse-api-engineer](https://github.com/kalil0321/reverse-api-engineer), MIT)다. Claude Code·Codex·Cursor·OpenCode 등 기존 에이전트를 두뇌로 쓴다.

## 1. 설치

desktop 셋업 모듈이 설치와 설정을 보장한다.

```powershell
& "$HOME\silent_sdk\devices\desktop\scripts\setup-reverse-api-engineer.ps1"
```

- PyPI `reverse-api-engineer==0.20.0`을 uv tool로 설치한다(uv가 없으면 공식 standalone installer로 `~/.local/bin`에 함께 설치).
- 다시 실행 시: 명령이 있고 버전이 0.20.0이며 아래 보장값이 설정에 있으면 건너뛴다. 빠진 부분만 복구한다.
- 실제 탐색에는 Node.js/npx와 Chrome이 필요하다(전체 셋업의 nodejs·chrome 단계가 설치).

## 2. 설정과 데이터 위치

| 구분 | 위치 | 내용 |
| --- | --- | --- |
| 설정 템플릿 | `tools/reverse-api-engineer/config.example.json` (이 폴더) | 보장값 원본. 비밀값 없음 |
| 실행 래퍼 | `tools/reverse-api-engineer/rae.ps1` (이 폴더) | 데이터 위치를 고정해 실행 |
| 실제 데이터 | `~/.reverse-api/` (저장소 밖) | 설정·기록(HAR)·생성 클라이언트·브라우저 프로필 |

보장값은 템플릿이 정본이고, 모듈이 실제 데이터 폴더의 `config.json`에 반영한다. 템플릿에 없는 키는 사용자가 바꾼 값을 그대로 둔다.

- `sdk: opencode`, `opencode_model: big-pickle` — 무료 OpenCode 경로가 설정 기본값이다(도구 기본값인 Claude 로그인·유료 경로 대신; 모델 선택 기준은 [device-and-setup.md §2](../../docs/agent/rules/device-and-setup.md#2-ai-모델-선택)).
- `hide_credentials: true` — 쿠키·토큰·키·비밀번호를 모델에게 가려서 보여준다.
- `agent_provider: chrome-mcp`, `output_language: python`

데이터를 저장소 안에 두지 않는 이유: 기록 파일(HAR)과 생성된 클라이언트의 `.env`에는 실제 쿠키·토큰이 평문으로 남는다. silent_sdk는 공개 저장소라, 데이터 폴더가 저장소 안에 있으면 실수 커밋 한 번으로 유출된다. 생성된 클라이언트 코드는 검토한 뒤 필요한 것만 저장소로 복사해 온다.

## 3. 사용법

```powershell
# 데이터 위치를 고정한 래퍼로 실행 (권장)
& "$HOME\silent_sdk\tools\reverse-api-engineer\rae.ps1" agent --headless -u https://example.com/jobs -p "List open roles"

# 설치된 명령 직접 실행 (RAE_HOME이 저장소 안을 가리키지 않을 때만)
reverse-api-engineer agent --headless -u https://example.com/jobs -p "List open roles"

# 실행 전 점검만 (브라우저·모델 호출 없음)
reverse-api-engineer agent --headless --dry-run -u https://example.com/jobs -p "List open roles"

# 기록 삭제 (미리보기 후 실행)
reverse-api-engineer purge --all --dry-run
reverse-api-engineer purge --all
```

## 4. 주의

- 텔레메트리: 자체 코드에 텔레메트리·분석 전송이 없음을 2026-12-29 격리 실측으로 확인했다. 모델 호출은 설정한 에이전트 쪽으로 나간다.
- 자격증명 가리기는 완전하지 않다. 스크린샷·페이지 내용·도구 오류로는 비밀값이 모델에 보일 수 있다고 공식 문서가 밝힌다. 비밀값 취급 기준은 [SECURITY.md](../../SECURITY.md)에 있다.
- 로그인한 사이트를 다룬 뒤에는 `purge`로 기록을 지울 수 있다. 생성 클라이언트의 `.env`에는 실제 값이 들어간다.
- 실제 탐색·클라이언트 생성은 아직 미확인이다(2026-12-29 기준 설치·dry-run까지 실측). 무료 OpenCode 경로로 실제 생성이 되는지는 첫 실사용 때 확인한다.
- 업데이트: 버전을 올릴 때는 모듈의 `$raeVersion`을 바꾸고 다시 실행한다.
