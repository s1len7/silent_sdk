# TODO

silent_sdk 개선 작업 목록입니다. 끝나면 항목을 지웁니다.

## SKIP 판정

- 리눅스·macOS bash 모듈 의미 점검: 파일 존재만이 아니라 PATH, 실행 권한, 서비스 등록, 그룹 소속까지 확인하는지 모듈별로 본다. 기계적 점검(89개 중 대부분 `command -v` 확인, 확인 없는 모듈 26개는 설정·스킬 모듈)까지는 끝났고, 의미 점검이 남았다.

## 로그

- 로그 포맷 통일: 모듈 출력 첫 줄 형식(환경 정보, 분기 결과, 완료·SKIP·FAIL 사유), 전체 셋업 요약 표 형식(모듈명, 결과, 소요시간, 사유), 파일 로그 logfmt를 맞춘다. 공용 로깅 함수에 형식 함수를 넣고 모듈이 손봐질 때마다 옮기는 방식.

## AI 에이전트 연동

- `desktop` Claude Code 3개 프로필 간편 전환 구성: 아래 3가지 유즈케이스를 서로 충돌 없이 한 줄 명령으로 오갈 수 있어야 한다.
  1. **순정 Anthropic 계정**: `ANTHROPIC_BASE_URL` / `ANTHROPIC_AUTH_TOKEN` / `ANTHROPIC_API_KEY` / `CLAUDE_CODE_AUTO_MODE_SERVER` 미설정
  2. **FreeLLMAPI**: `ANTHROPIC_BASE_URL`(루트 origin, `/v1` 제외 — 데스크톱 앱 `http://127.0.0.1:31415` 또는 서버 `http://localhost:3001`), `ANTHROPIC_AUTH_TOKEN`(통합 키 — `ANTHROPIC_API_KEY` 설정 금지), `CLAUDE_CODE_AUTO_MODE_SERVER=0`, Keys → Anthropic 탭 매핑(`default`/`opus`/`sonnet`/`haiku`) 확인
  3. **Codyssey**: 기존 `setup-codyssey-claude.ps1` 설정(`https://copa.codyssey.kr`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `ANTHROPIC_SMALL_FAST_MODEL`)
  - **전환 설계안(권장)**: `settings.json`을 매번 덮어쓰면 `ANTHROPIC_API_KEY` 잔존 충돌이 나므로, `CLAUDE_CONFIG_DIR`을 프로필별로 분리(`~/.claude`, `~/.claude-free`, `~/.claude-codyssey`)하고 PowerShell 래퍼 함수(`claude-official`, `claude-free`, `claude-codyssey`)로 실행해 필요 시 동시 실행까지 가능하게 한다.
