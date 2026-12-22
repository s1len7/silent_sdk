# TODO

silent_sdk 개선 작업 목록입니다. 끝나면 항목을 지웁니다.

## SKIP 판정

- 리눅스·macOS bash 모듈 의미 점검: 파일 존재만이 아니라 PATH, 실행 권한, 서비스 등록, 그룹 소속까지 확인하는지 모듈별로 본다. 기계적 점검(89개 중 대부분 `command -v` 확인, 확인 없는 모듈 26개는 설정·스킬 모듈)까지는 끝났고, 의미 점검이 남았다.

## 로그

- 로그 포맷 통일: 모듈 출력 첫 줄 형식(환경 정보, 분기 결과, 완료·SKIP·FAIL 사유), 전체 셋업 요약 표 형식(모듈명, 결과, 소요시간, 사유), 파일 로그 logfmt를 맞춘다. 공용 로깅 함수에 형식 함수를 넣고 모듈이 손봐질 때마다 옮기는 방식.

## AI 에이전트 연동

- `desktop` Claude Code 2개 프로필 전환 구성 (**`FreeLLMAPI` ↔ `Codyssey`**, 순정 Anthropic 구독은 범위 제외):
  1. **FreeLLMAPI**: `ANTHROPIC_BASE_URL`(루트 origin, `/v1` 제외 — 데스크톱 앱 `http://127.0.0.1:31415` 또는 서버 `http://localhost:3001`), `ANTHROPIC_AUTH_TOKEN`(통합 키 — `ANTHROPIC_API_KEY` 설정 금지), `CLAUDE_CODE_AUTO_MODE_SERVER=0`, Keys → Anthropic 탭 매핑(`default`/`opus`/`sonnet`/`haiku`) 확인
  2. **Codyssey**: 기존 `setup-codyssey-claude.ps1` 설정(`https://copa.codyssey.kr`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `ANTHROPIC_SMALL_FAST_MODEL`)
  - **전환 방식**: `~/.claude/settings.json`은 1개만 공유(`env` 블록에서 URL·키 제거)하고 PowerShell 래퍼(`claude-free`, `claude-codyssey`)가 실행 시 필요한 환경변수만 세팅·반대쪽 변수는 `Remove-Item Env:...`로 제거해 충돌 없이 오간다.
