# TODO

silent_sdk 개선 작업 목록입니다. 끝나면 항목을 지웁니다.

## SKIP 판정

- 리눅스·macOS bash 모듈 의미 점검: 파일 존재만이 아니라 PATH, 실행 권한, 서비스 등록, 그룹 소속까지 확인하는지 모듈별로 본다. 기계적 점검(89개 중 대부분 `command -v` 확인, 확인 없는 모듈 26개는 설정·스킬 모듈)까지는 끝났고, 의미 점검이 남았다.

## 로그

- 로그 포맷 통일: 모듈 출력 첫 줄 형식(환경 정보, 분기 결과, 완료·SKIP·FAIL 사유), 전체 셋업 요약 표 형식(모듈명, 결과, 소요시간, 사유), 파일 로그 logfmt를 맞춘다. 공용 로깅 함수에 형식 함수를 넣고 모듈이 손봐질 때마다 옮기는 방식.

## AI 에이전트 연동

- `desktop` Claude Code를 FreeLLMAPI로 연결: 유료 Anthropic 계정 대신 FreeLLMAPI의 Anthropic Messages 호환 엔드포인트(`POST /v1/messages`)를 바라보게 구성한다. `ANTHROPIC_BASE_URL`(루트 origin, `/v1` 제외 — 데스크톱 앱 기본 `http://127.0.0.1:31415` 또는 서버 `http://localhost:3001`), `ANTHROPIC_AUTH_TOKEN`(통합 키 — `ANTHROPIC_API_KEY`는 충돌로 기동 거부되므로 설정 금지), `CLAUDE_CODE_AUTO_MODE_SERVER=0`(auto mode 서버 리뷰 미지원 우회)을 쓰거나 `freellmapi setup-claude` / `freellmapi launch`로 연동한다. Keys → Anthropic 탭의 모델 패밀리 매핑(`default`/`opus`/`sonnet`/`haiku`)도 함께 확인.
